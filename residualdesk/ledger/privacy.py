"""Reconstruction guard for exact cohort sums.

Published rows give every reader both a cohort's member set and its exact
integer total. A family of such rows is only safe while no signed linear
combination of its membership vectors isolates a single sample: combining
that combination with the published totals would otherwise recover the
sample's raw residual. The membership vectors are 0/1 rows over the sample
key universe, so the offending combinations are precisely the unit vectors
lying in their rational row space. Reduced row echelon form exposes them
directly because a unit vector appears there as a row with one nonzero
entry. Totals are never inspected; the decision rests on membership alone,
so a held total cannot leak through the decision itself.
"""
from fractions import Fraction


def _rref(rows):
    """Return exact reduced row echelon form rows as sparse index maps."""
    matrix = [dict(row) for row in rows]
    pivot_row = 0
    for column in sorted({key for row in matrix for key in row}):
        source = next((index for index in range(pivot_row, len(matrix))
                       if matrix[index].get(column, 0) != 0), None)
        if source is None:
            continue
        matrix[pivot_row], matrix[source] = matrix[source], matrix[pivot_row]
        scale = matrix[pivot_row][column]
        matrix[pivot_row] = {key: value / scale for key, value in matrix[pivot_row].items()}
        pivot = matrix[pivot_row]
        for index in range(len(matrix)):
            if index == pivot_row:
                continue
            factor = matrix[index].pop(column, Fraction(0))
            if factor == 0:
                continue
            for key, value in pivot.items():
                if key == column:
                    continue
                updated = matrix[index].get(key, Fraction(0)) - factor * value
                if updated != 0:
                    matrix[index][key] = updated
                else:
                    matrix[index].pop(key, None)
        pivot_row += 1
    return [row for row in matrix if row]


def exposed_samples(cohorts, candidate=()):
    """Return sample keys whose raw residual a reader could reconstruct.

    ``cohorts`` are the already public member sets of one snapshot and
    ``candidate`` is the membership set considered for publication. The
    result is empty exactly when releasing the candidate next to the public
    rows stays safe.
    """
    member_sets = [set(members) for members in cohorts]
    member_sets.append(set(candidate))
    columns = {}
    for members in member_sets:
        for key in members:
            if key not in columns:
                columns[key] = len(columns)
    names = [None] * len(columns)
    for key, index in columns.items():
        names[index] = key
    rows = [{columns[key]: 1 for key in members} for members in member_sets]
    return {names[next(iter(row))] for row in _rref(rows) if len(row) == 1}
