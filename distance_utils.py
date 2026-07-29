"""
distance_utils.py
------------------
Utilities to build a Manager x Branch distance/duration matrix.

Two modes:
1. Google Maps Distance Matrix API (real driving distance/duration) - requires an API key.
2. Haversine straight-line fallback (no API key needed, less accurate).

Google's Distance Matrix API limits (standard usage):
- Max 25 origins OR 25 destinations per request
- Max 100 elements (origins x destinations) per request
We batch requests to respect this.
"""

import math
import time
import requests
import pandas as pd


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km between two lat/lon points."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def build_haversine_matrix(managers_df, branches_df):
    """
    Returns:
        distance_km: DataFrame [manager_name x branch_name] in km
        duration_min: None (not available without a routing API)
    """
    dist = pd.DataFrame(
        index=managers_df["Manager"],
        columns=branches_df["Branch"],
        dtype=float,
    )
    for _, m in managers_df.iterrows():
        for _, b in branches_df.iterrows():
            dist.loc[m["Manager"], b["Branch"]] = haversine_km(
                m["Lat"], m["Lng"], b["Lat"], b["Lng"]
            )
    return dist, None


def _chunk(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i : i + n]


def build_google_matrix(managers_df, branches_df, api_key, progress_callback=None):
    """
    Calls Google Maps Distance Matrix API (driving mode) in batches.

    Returns:
        distance_km: DataFrame [manager_name x branch_name] in km
        duration_min: DataFrame [manager_name x branch_name] in minutes
        errors: list of warning strings (e.g. elements that failed and fell back to Haversine)
    """
    url = "https://maps.googleapis.com/maps/api/distancematrix/json"

    distance_km = pd.DataFrame(index=managers_df["Manager"], columns=branches_df["Branch"], dtype=float)
    duration_min = pd.DataFrame(index=managers_df["Manager"], columns=branches_df["Branch"], dtype=float)
    errors = []

    branch_chunks = list(_chunk(list(branches_df.index), 25))
    total_steps = len(managers_df) * len(branch_chunks)
    step = 0

    for _, m in managers_df.iterrows():
        origin = f"{m['Lat']},{m['Lng']}"
        for chunk in branch_chunks:
            chunk_branches = branches_df.loc[chunk]
            destinations = "|".join(f"{r.Lat},{r.Lng}" for r in chunk_branches.itertuples())

            params = {
                "origins": origin,
                "destinations": destinations,
                "mode": "driving",
                "units": "metric",
                "key": api_key,
            }

            try:
                resp = requests.get(url, params=params, timeout=20)
                data = resp.json()
            except Exception as e:
                errors.append(f"طلب فشل لمدير {m['Manager']}: {e}")
                data = {"status": "REQUEST_FAILED"}

            if data.get("status") != "OK":
                errors.append(
                    f"Google API رجع status={data.get('status')} للمدير {m['Manager']} "
                    f"(تم استخدام المسافة المستقيمة كبديل لهذه الدفعة)"
                )
                # fallback to haversine for this batch
                for r in chunk_branches.itertuples():
                    branch_name = r._1
                    distance_km.loc[m["Manager"], branch_name] = haversine_km(m["Lat"], m["Lng"], r.Lat, r.Lng)
                    duration_min.loc[m["Manager"], branch_name] = None
            else:
                elements = data["rows"][0]["elements"]
                for r, el in zip(chunk_branches.itertuples(), elements):
                    branch_name = r._1
                    if el.get("status") == "OK":
                        distance_km.loc[m["Manager"], branch_name] = el["distance"]["value"] / 1000.0
                        duration_min.loc[m["Manager"], branch_name] = el["duration"]["value"] / 60.0
                    else:
                        errors.append(
                            f"لا يوجد طريق قيادة بين {m['Manager']} و {branch_name} "
                            f"(status={el.get('status')}) - تم استخدام المسافة المستقيمة"
                        )
                        distance_km.loc[m["Manager"], branch_name] = haversine_km(m["Lat"], m["Lng"], r.Lat, r.Lng)
                        duration_min.loc[m["Manager"], branch_name] = None

            step += 1
            if progress_callback:
                progress_callback(step / total_steps)
            time.sleep(0.02)  # be gentle with rate limits

    return distance_km, duration_min, errors
