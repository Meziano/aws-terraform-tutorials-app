from shared.db import connect

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id         UUID PRIMARY KEY,
        email      TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tutorials (
        id          SERIAL PRIMARY KEY,
        title       VARCHAR(200) NOT NULL,
        url         TEXT NOT NULL,
        description TEXT NOT NULL CHECK (length(trim(description)) > 0),
        author_id   UUID NOT NULL REFERENCES users(id),
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS ratings (
        tutorial_id INTEGER NOT NULL REFERENCES tutorials(id) ON DELETE CASCADE,
        user_id     UUID NOT NULL REFERENCES users(id),
        stars       SMALLINT NOT NULL CHECK (stars BETWEEN 1 AND 5),
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (tutorial_id, user_id)
    )
    """,
]

# Demo data so that GET /tutorials has something to show (safe to run again).
# The tutorials get no fixed id, so the SERIAL counter stays correct.
SEED = [
    """
    INSERT INTO users (id, email) VALUES
        ('00000000-0000-0000-0000-000000000001', 'demo-author@example.com'),
        ('00000000-0000-0000-0000-000000000002', 'demo-rater1@example.com'),
        ('00000000-0000-0000-0000-000000000003', 'demo-rater2@example.com')
    ON CONFLICT (id) DO NOTHING
    """,
    """
    INSERT INTO tutorials (title, url, description, author_id)
    SELECT 'Terraform tutorials', 'https://developer.hashicorp.com/terraform/tutorials',
           'Official introduction to Terraform.',
           '00000000-0000-0000-0000-000000000001'
    WHERE NOT EXISTS (
        SELECT 1 FROM tutorials
        WHERE url = 'https://developer.hashicorp.com/terraform/tutorials')
    """,
    """
    INSERT INTO tutorials (title, url, description, author_id)
    SELECT 'AWS Lambda developer guide', 'https://docs.aws.amazon.com/lambda/latest/dg/welcome.html',
           'How Lambda functions work.',
           '00000000-0000-0000-0000-000000000001'
    WHERE NOT EXISTS (
        SELECT 1 FROM tutorials
        WHERE url = 'https://docs.aws.amazon.com/lambda/latest/dg/welcome.html')
    """,
    """
    INSERT INTO ratings (tutorial_id, user_id, stars)
    SELECT id, '00000000-0000-0000-0000-000000000002', 5 FROM tutorials
    WHERE url = 'https://developer.hashicorp.com/terraform/tutorials'
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO ratings (tutorial_id, user_id, stars)
    SELECT id, '00000000-0000-0000-0000-000000000003', 4 FROM tutorials
    WHERE url = 'https://developer.hashicorp.com/terraform/tutorials'
    ON CONFLICT DO NOTHING
    """,
]

LIST_TABLES = """
    SELECT table_name
    FROM information_schema.tables
    WHERE table_schema = 'public'
    ORDER BY table_name
"""


def lambda_handler(event, context):
    conn = connect()
    try:
        for statement in SCHEMA + SEED:
            conn.run(statement)
        rows = conn.run(LIST_TABLES)
    finally:
        conn.close()
    return {"tables": [row[0] for row in rows]}
