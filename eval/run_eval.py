from pathlib import Path
import json

from app.retrieval import multi_language_search
from app.db import connect
from app.config import MIN_SCORE

HERE = Path(__file__).parent


def matches(row, exp):
    if row[0] != exp['source']:
        return False
    return exp['page'] is None or row[1] == exp['page']


with open(HERE / "questions.json", encoding="utf-8") as file:
    data = json.load(file)

hits = 0
recall_sum = 0
answerable = 0
refusals_ok = 0
refusal_total = 0

with connect() as conn:
    total_cost = 0
    for d in data:
        rows, cost = multi_language_search(conn, d['question'], d['course_id'])
        top = rows[0]
        expected = d['expected']

        if not expected:
            refusal_total += 1
            ok = top[3] < MIN_SCORE
            refusals_ok += ok
            mark = '\u2713' if ok else '\u2717'
            print(f"{mark} {d['id']:<5} refusal      top: {top[0]} p{top[1]} ({top[3]:.2f})")
            continue

        answerable += 1
        hit_1 = any(matches(top, exp) for exp in expected)

        found = 0
        for exp in expected:
            for row in rows:
                if matches(row, exp):
                    found += 1
                    break
        recall = found / len(expected)

        hits += hit_1
        recall_sum += recall
        mark = '\u2713' if hit_1 else '\u2717'
        total_cost += cost
        print(f"{mark} {d['id']:<5} recall {found}/{len(expected)}  top: {top[0]} p{top[1]} ({top[3]:.2f})")

print(f"total cost: {total_cost}")
print(f"hit@1: {hits}/{answerable}   recall@k: {recall_sum / answerable:.2f}   refusals: {refusals_ok}/{refusal_total}")