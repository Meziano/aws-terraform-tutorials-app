from shared.db import connect
from shared.responses import json_response

QUERY = """
    SELECT t.id, t.title, t.url, t.description, t.created_at,
           ROUND(AVG(r.stars), 1) AS avg_stars,
           COUNT(r.stars) AS rating_count
    FROM tutorials t
    LEFT JOIN ratings r ON r.tutorial_id = t.id
    GROUP BY t.id
    ORDER BY t.created_at DESC, t.id DESC
"""


def lambda_handler(event, context):
    conn = connect()
    try:
        rows = conn.run(QUERY)
    finally:
        conn.close()

    tutorials = [
        {
            "id": row[0],
            "title": row[1],
            "url": row[2],
            "description": row[3],
            "created_at": row[4],
            "avg_stars": row[5],
            "rating_count": row[6],
        }
        for row in rows
    ]
    return json_response(200, {"tutorials": tutorials})
