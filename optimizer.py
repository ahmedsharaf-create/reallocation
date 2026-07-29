"""
optimizer.py
------------
Capacitated assignment: assign every branch to exactly one manager while
respecting each manager's fixed capacity (Max Branches), minimizing total
travel distance.

Modeled as an Integer Linear Program (Transportation Problem) and solved
with PuLP's CBC solver (bundled, no external dependency / no internet needed).
"""

import pandas as pd
import pulp


def optimize_assignment(distance_km: pd.DataFrame, managers_df: pd.DataFrame):
    """
    distance_km: DataFrame, index=Manager, columns=Branch, values=distance in km
    managers_df: DataFrame with columns [Manager, MaxBranches]

    Returns:
        assignment_df: DataFrame [Branch, Manager, DistanceKM]
        status: solver status string
    """
    managers = list(distance_km.index)
    branches = list(distance_km.columns)

    capacity = dict(zip(managers_df["Manager"], managers_df["MaxBranches"]))

    total_capacity = sum(capacity[m] for m in managers)
    if total_capacity != len(branches):
        raise ValueError(
            f"مجموع Max Branches للمديرين ({total_capacity}) لا يساوي عدد الفروع الكلي ({len(branches)}). "
            "لازم يتساووا بالظبط عشان كل فرع يتوزع مرة واحدة وكل مدير ياخد عدده بالظبط."
        )

    prob = pulp.LpProblem("Branch_Assignment", pulp.LpMinimize)

    # decision vars: x[m, b] = 1 if branch b assigned to manager m
    x = pulp.LpVariable.dicts(
        "assign", (managers, branches), cat="Binary"
    )

    # objective: minimize total distance
    prob += pulp.lpSum(
        distance_km.loc[m, b] * x[m][b] for m in managers for b in branches
    )

    # each branch assigned to exactly one manager
    for b in branches:
        prob += pulp.lpSum(x[m][b] for m in managers) == 1, f"branch_{b}_assigned_once"

    # each manager gets exactly their fixed capacity
    for m in managers:
        prob += pulp.lpSum(x[m][b] for b in branches) == capacity[m], f"manager_{m}_capacity"

    solver = pulp.PULP_CBC_CMD(msg=0)
    prob.solve(solver)

    status = pulp.LpStatus[prob.status]

    rows = []
    for m in managers:
        for b in branches:
            if pulp.value(x[m][b]) > 0.5:
                rows.append({"Branch": b, "Manager": m, "DistanceKM": distance_km.loc[m, b]})

    assignment_df = pd.DataFrame(rows)
    return assignment_df, status
