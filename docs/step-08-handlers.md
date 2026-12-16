# Step 8: The first real handler, `get_tutorials`

## 1. What are we going to build?

Until now `GET /tutorials` ended in the placeholder of step 5, which only reported `db_reachable`. In this step the function becomes **real**: `get_tutorials` reads the tutorials from the database, adds the average rating and the number of ratings to each one, and returns the list as JSON.

To have something to read, `init_db` also writes a small set of **demo data**. The tables are empty after every new database, and the first handler that can create rows comes only in step 9.

No new AWS resource is created. The 26 resources of steps 2 to 6 stay the same, and the Lambda functions are **updated in place** because their code package changes. The route, the integration and the permission of `GET /tutorials` exist since step 6, so this step needs no Terraform change except three comments.

| What | Where |
|---|---|
| A helper that turns a result into a JSON response | `backend/shared/responses.py` |
| The real `get_tutorials` handler | `backend/get_tutorials/handler.py` |
| The libraries of `get_tutorials` | `backend/get_tutorials/requirements.txt` |
| The demo data, added to the schema of step 7 | `backend/init_db/handler.py` |
| A version pin for one library | `backend/init_db/requirements.txt` |
| Three comments about the step numbers | `infra/lambda.tf` |

The steps of the whole project:

| Step | Topic |
|---|---|
| 1 to 7 | Structure, Cognito, network, RDS, Lambda, API Gateway, schema and build pipeline |
| **8** | **The real `get_tutorials` handler and demo data (this step)** |
| 9 | `POST /tutorials` |
| 10 | `POST /tutorials/{id}/rating` |
| 11 | The frontend |

At the end of this step:

- `init_db` creates the tables **and** the demo data, and it is still safe to run twice,
- `curl` with a valid token answers `200` with a JSON list of two tutorials,
- the first tutorial in the list has `"avg_stars": null` and `"rating_count": 0`, the second has `"avg_stars": 4.5` and `"rating_count": 2`,
- `curl` without a token or with a wrong token still answers `401`.

## 2. Prerequisites

- Step 7 is done and merged: `main` contains the tag `step-07`.
- The virtual environment of step 7 is active (the prompt starts with `(.venv)`). Otherwise `source .venv/bin/activate` activates it.
- The AWS credentials work:

```bash
aws sts get-caller-identity
```

- If the stack was destroyed after step 7, the plan below shows **26 to add** and the apply takes 12 to 15 minutes (the database needs 8 to 10 minutes). Cognito gets new IDs, and **the users are gone** with the old pool. A new sign-up is needed for the test (see step 2). If the stack still exists, the plan shows **0 to add, 4 to change**.
- The step starts on its own branch:

```bash
git switch main
git switch -c step-08-handlers
```

## 3. The concepts

### From a placeholder to a real query

The handler runs one SQL statement and turns the rows into a list of dictionaries:

```sql
SELECT t.id, t.title, t.url, t.description, t.created_at,
       ROUND(AVG(r.stars), 1) AS avg_stars,
       COUNT(r.stars) AS rating_count
FROM tutorials t
LEFT JOIN ratings r ON r.tutorial_id = t.id
GROUP BY t.id
ORDER BY t.created_at DESC, t.id DESC
```

| Part | Meaning |
|---|---|
| `LEFT JOIN ratings` | Every tutorial stays in the result, **also those without ratings**. A normal `JOIN` would drop them |
| `GROUP BY t.id` | All ratings of one tutorial are folded into one row |
| `AVG(r.stars)` | The average of the stars. Without ratings it is `NULL`, which becomes `null` in JSON |
| `ROUND(..., 1)` | One decimal place: `4.5` instead of `4.50000000000000000000` |
| `COUNT(r.stars)` | The number of ratings. It counts only rows that have a value, so a tutorial without ratings gets `0`. `COUNT(*)` would give `1`, because the `LEFT JOIN` still produces one row |
| `ORDER BY t.created_at DESC, t.id DESC` | Newest first. The `id` decides if two tutorials have the same time, so the order is always the same |

`GROUP BY t.id` is enough for the other `t.` columns, because `id` is the primary key and the other columns depend on it.

### Values that JSON cannot write

`json.dumps` knows strings, numbers, lists and dictionaries. The database returns two other types:

| Type | Where it comes from | Result of `json.dumps` without help |
|---|---|---|
| `datetime` | `created_at` | `TypeError: Object of type datetime is not JSON serializable` |
| `Decimal` | `ROUND(AVG(...), 1)` returns a `numeric` | The same error |

`json.dumps` accepts a function `default=`. It is called for every value that JSON cannot write, and it returns something that JSON can. The helper turns a `datetime` into an ISO string (`2026-12-15T20:13:34.170249+00:00`) and a `Decimal` into a `float`. For any other type it raises an error, so a new type does not slip through unnoticed.

### The response contract

Behind API Gateway with payload format 2.0 (step 6), a function returns a dictionary with `statusCode`, `headers` and `body`, and the body is a **string**. `json_response(status_code, body)` builds this dictionary in one place. Steps 9 and 10 use the same helper for `201`, `400` and the other answers.

`init_db` is different. It is called directly with `aws lambda invoke`, not through API Gateway, so it returns a plain dictionary without `statusCode`.

### The demo data

A new database has empty tables, so `GET /tutorials` would only answer `{"tutorials": []}`. That proves the connection, but not the query. The demo data makes the average visible:

| Table | Rows |
|---|---|
| `users` | Three demo users with fixed UUIDs: one author and two raters |
| `tutorials` | Two tutorials, both written by the demo author |
| `ratings` | The two raters give the first tutorial 5 and 4 stars. The second tutorial gets no rating |

The result is an average of 4.5 with 2 ratings for the first tutorial, and `null` with 0 for the second.

Three details matter:

- **Fixed UUIDs for the users.** `tutorials.author_id` is a required foreign key, so a tutorial needs an existing user first. The demo UUIDs (`00000000-0000-0000-0000-00000000000X`) cannot clash with a real Cognito `sub`, which is a random UUID.
- **No fixed `id` for the tutorials.** The column is `SERIAL`, so the database counts. If the seed wrote `id = 1` by hand, the counter would stay at 1, and the first `POST /tutorials` in step 9 would fail with a duplicate key. Without an explicit id, the counter moves on.
- **Safe to run twice.** A tutorial is inserted only `WHERE NOT EXISTS` a row with the same URL. Users and ratings use `ON CONFLICT ... DO NOTHING`, which skips a row whose primary key already exists. The second run changes nothing.

The demo data lives in `init_db`, which is the function that already builds the schema. The tag `step-07` does not change.

### Why this step needs no Terraform change

| Part | Already there since |
|---|---|
| The route `GET /tutorials`, the authorizer and the permission | Step 6 |
| The five `DB_*` environment variables of every function | Step 5 (`local.db_environment`) |
| The build folder as the source of the zips | Step 7 |

Only the code and the `requirements.txt` change. `tf plan` still notices it, because the zip changes and with it `source_code_hash`.

### Every function needs its own libraries

`build.sh` runs `pip install` only if the `requirements.txt` of that function has content. The file of `get_tutorials` was empty, because the placeholder needed no library. The real handler imports `shared.db`, which imports `pg8000`. With an empty file, the function fails at the first call with `No module named 'pg8000'`.

### Why `python-dateutil<3` is pinned

`pg8000` needs `python-dateutil` (version 2.8.2 or newer). Without a limit, pip takes the newest one, which is version 3. The Lambda runtime brings its own `boto3` and `botocore`, and they need `python-dateutil` below 3. A copy inside the zip takes precedence over the one of the runtime. Our handlers do not import `boto3`, so nothing breaks today, but a later step that does would fail with a strange import error. The pin `python-dateutil<3` removes the risk. On a computer that has `botocore` installed (for example the AWS CLI in the same Python), the build also prints `ERROR: pip's dependency resolver does not currently take into account ...` without the pin.

## 4. The code

Step 8 changes these files:

| File | Change |
|---|---|
| `backend/shared/responses.py` | from empty to the JSON helper |
| `backend/get_tutorials/handler.py` | the placeholder of step 5 becomes the real handler |
| `backend/get_tutorials/requirements.txt` | from empty to two lines |
| `backend/init_db/handler.py` | the demo data is added |
| `backend/init_db/requirements.txt` | one line is added |
| `infra/lambda.tf` | three comments |

### `backend/shared/responses.py`

`shared/responses.py` has been an empty file since step 1.

```python
import json
from datetime import date, datetime
from decimal import Decimal


def _default(value):
    """json.dumps cannot handle dates and Decimals (AVG returns a Decimal)."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def json_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=_default),
    }
```

### `backend/get_tutorials/requirements.txt` and `backend/init_db/requirements.txt`

Both files get the same two lines:

```
pg8000>=1.31,<2
python-dateutil<3
```

### `backend/get_tutorials/handler.py`

```python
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
```

- `conn.run(QUERY)` returns a list of rows, and each row is a list in the order of the `SELECT`.
- `try ... finally` closes the connection even if the query fails.
- `created_at` and `avg_stars` are passed on as they are. `json_response` converts them.

### `backend/init_db/handler.py`

`SCHEMA` and `LIST_TABLES` stay exactly as in step 7. A new list `SEED` is added between them, and the loop in the handler runs both lists:

```python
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
```

```python
def lambda_handler(event, context):
    conn = connect()
    try:
        for statement in SCHEMA + SEED:
            conn.run(statement)
        rows = conn.run(LIST_TABLES)
    finally:
        conn.close()
    return {"tables": [row[0] for row in rows]}
```

- The order matters: `users` first, then `tutorials`, then `ratings`, because of the foreign keys.
- The answer keeps its shape from step 7, so the test of step 7 stays valid.

### `infra/lambda.tf`: three comments

No resource changes. Three comments carried the old plan and now name the right steps:

```hcl
# The first function: GET /tutorials (placeholder in steps 6 and 7, real handler from step 8 on)
# POST /tutorials (placeholder until step 9)
# POST /tutorials/{id}/rating (placeholder until step 10)
```

They sit above `get_tutorials`, `create_tutorial` and `rate_tutorial`. A change in a comment does not appear in `tf plan`.

## 5. Why it is done this way

| Decision | Reason |
|---|---|
| **Only `get_tutorials` in this step** | One thing to test. If something fails, there are few possible causes: the build, the query or the data. `POST /tutorials` and the rating follow in steps 9 and 10 |
| **`LEFT JOIN` instead of `JOIN`** | A tutorial without ratings must still appear in the list |
| **Rounding in SQL** | The database does it once, and the function does not need to know about decimals |
| **A shared `json_response`** | One place for the headers and the conversion of dates and decimals. Steps 9 and 10 use it too |
| **`default=` hook that rejects unknown types** | A new type fails loudly with a clear message, instead of being turned into something wrong |
| **Demo data in `init_db`** | The function already owns the schema, and it already has the right to write. A second function for the demo data would add a resource |
| **Fixed UUIDs for demo users only** | They are recognisable, and they cannot clash with a Cognito `sub` |
| **Tutorials inserted without an `id`** | The `SERIAL` counter stays correct for the `POST` of step 9 |
| **`WHERE NOT EXISTS` on the URL** | `tutorials` has no unique constraint on the URL. The check in the statement keeps the second run from adding duplicates. A unique constraint would be stricter, but it changes the schema of step 7 |
| **A `requirements.txt` for every real function** | `build.sh` installs only what a function lists. A function without the file has no `pg8000` |
| **`python-dateutil<3`** | The zip must not shadow the libraries of the Lambda runtime |
| **No Terraform change** | The route, the permission and the variables exist already. The less changes, the easier it is to find a problem |

## 6. Run and verify

### Build

The virtual environment has to be active (the prompt starts with `(.venv)`).

```bash
./backend/build.sh
ls backend/build/get_tutorials
```

`get_tutorials` now shows `handler.py`, `pg8000`, `dateutil`, `shared` and a few more library folders. In step 7 it showed only `handler.py` and `shared`. The build prints no `ERROR: pip's dependency resolver` line.

A short check of the files, because a pasted command can end up inside a file (see section 7):

```bash
for f in backend/shared/responses.py backend/get_tutorials/handler.py backend/init_db/handler.py; do
  python3 -m py_compile "$f" && echo "ok: $f"
done
wc -l backend/shared/responses.py backend/get_tutorials/handler.py backend/init_db/handler.py
grep -n "^cat \|^EOF" backend/*/handler.py backend/shared/*.py
head -2 backend/init_db/handler.py
```

- All three files print `ok:`.
- The line counts are **20**, **34** and **90**.
- The `grep` prints nothing.
- `head -2` starts with `from shared.db import connect`.

### Plan and apply

```bash
cd infra
tf fmt
tf validate
tf plan -out="actions.tfplan"
```

Expected:

| Situation | Plan |
|---|---|
| The stack is destroyed (state is empty) | **26 to add, 0 to change, 0 to destroy** |
| The stack from step 7 still exists | **0 to add, 4 to change, 0 to destroy**. All four functions get a new package, because `shared/` is copied into each of them |

Anything with `destroy` or `# forces replacement` is wrong. The plan file is not rebuilt between `plan` and `apply`: running `build.sh` in between changes the zips, and the apply ends with `Saved plan is stale`.

```bash
tf apply actions.tfplan
```

If the database is created again, the apply takes 12 to 15 minutes.

### Test 1: the tables and the demo data

```bash
cd ..    # the repository root
aws lambda invoke --function-name tutorials-app-init-db \
  --cli-binary-format raw-in-base64-out response.json
cat response.json
```

Expected: `{"tables": ["ratings", "tutorials", "users"]}`, and **no** `FunctionError` in the terminal output. `StatusCode: 200` only says that the call worked. The content of `response.json` is what counts.

The same two commands run a second time. The answer is identical, and there is no error. This is the effect of `IF NOT EXISTS`, `WHERE NOT EXISTS` and `ON CONFLICT`. Test 3 shows that the list still has exactly two entries afterwards.

### Test 2: sign-up and token

The users are gone after a destroy, so the sign-up is repeated (step 2, Test 1). Then the code from the address bar is exchanged for an ID token with the commands of step 6, Test 4. Afterwards:

```bash
echo "${#ID_TOKEN} characters"
```

A real token has more than 800 characters. The code works once and only for a few minutes.

### Test 3: the list

```bash
curl -s -H "Authorization: Bearer $ID_TOKEN" \
  "$(cd infra && tf output -raw api_url)/tutorials" | jq
```

Expected, with other timestamps:

```json
{
  "tutorials": [
    {
      "id": 2,
      "title": "AWS Lambda developer guide",
      "url": "https://docs.aws.amazon.com/lambda/latest/dg/welcome.html",
      "description": "How Lambda functions work.",
      "created_at": "2026-12-15T20:13:34.170249+00:00",
      "avg_stars": null,
      "rating_count": 0
    },
    {
      "id": 1,
      "title": "Terraform tutorials",
      "url": "https://developer.hashicorp.com/terraform/tutorials",
      "description": "Official introduction to Terraform.",
      "created_at": "2026-12-15T20:13:34.166684+00:00",
      "avg_stars": 4.5,
      "rating_count": 2
    }
  ]
}
```

| Check | Expected |
|---|---|
| Number of entries | Exactly **2**. `jq '.tutorials \| length'` prints `2`, also after a second run of `init_db` |
| First entry | The newer tutorial, `avg_stars: null` and `rating_count: 0`. The `LEFT JOIN` kept it |
| Second entry | `avg_stars: 4.5` and `rating_count: 2` |
| `created_at` | A readable ISO string |
| `db_reachable` | **Not** in the answer. If it is there, the zip holds the placeholder (see section 7) |

### Test 4: no token and a wrong token

```bash
curl -si "$(cd infra && tf output -raw api_url)/tutorials" | head -1
curl -si -H "Authorization: Bearer not-a-real-token" "$(cd infra && tf output -raw api_url)/tutorials" | head -1
```

Both print `HTTP/2 401`. The authorizer of step 6 still stops the request before the function starts.

### Test 5 (optional): the logs

```bash
aws logs tail /aws/lambda/tutorials-app-get-tutorials --since 15m
```

The output has the lines `START`, `END` and `REPORT` and no `ERROR`. The first call after a pause is a cold start: its `REPORT` line has an `Init Duration`, which is longer than the following calls.

### Cleanup

```bash
cd infra
tf destroy
tf state list          # prints nothing
```

### Commit, merge, tag

```bash
git status                  # no tfvars, no tfstate, no tfplan, no backend/build, no infra/build, no .venv in the list
git add -A
git commit -m "Step 8: real get_tutorials handler, JSON helper and demo data"
git switch main
git merge --no-ff step-08-handlers
git tag -a step-08 -m "Real get_tutorials handler"
git push origin main --tags
git branch -d step-08-handlers
```

`docs/step-08-handlers.md` and the change in the root `README.md` are part of the commit.

## 7. Typical problems

Error texts can differ slightly between tool and library versions. The cause column matters more than the exact wording.

| Symptom | Likely cause |
|---|---|
| `FunctionError: "Unhandled"` in the output of `aws lambda invoke` | The function raised an error. The message is in the output file: `cat response.json` (not `at`, which is a different command). The log shows the traceback with the line number |
| `NameError: name 'cat' is not defined` at line 1 of `handler.py` | A shell command was pasted **into** the file, for example `cat > backend/init_db/handler.py <<'EOF'` as its first line. `py_compile` does not catch it, because Python reads the line as a valid expression. `head -2` of the file shows it, and so does the line count of section 6 (two lines too many). Deleting the two shell lines and running build, plan and apply fixes it |
| A file has the wrong number of lines, or `SyntaxError` with repeated text | A long paste into the terminal was garbled. The line count of section 6 shows it. The file is written again in shorter pieces |
| `No module named 'pg8000'` | The `requirements.txt` of that function is empty, or `build.sh` was not run before the plan. `ls backend/build/get_tutorials` has to show `pg8000` |
| The answer of `GET /tutorials` still shows `db_host` and `db_reachable` | The zip holds the placeholder of step 5. The build was not run before `tf plan`, or the handler was not saved. `unzip -p infra/build/get_tutorials.zip handler.py` shows which code is inside |
| `{"tutorials": []}` | `init_db` was not run after the apply, so the tables are empty |
| `relation "tutorials" does not exist` | `init_db` was not run after the apply. The tables are created by `init_db` only |
| `TypeError: Object of type Decimal is not JSON serializable` | The answer is built with `json.dumps` and without `json_response`, or the `default=` hook is missing |
| `insert or update on table "tutorials" violates foreign key constraint` | The users were not inserted first. In `SEED`, the statement for `users` has to come before the others |
| `Task timed out after 10.00 seconds` | The function cannot reach the database in time. `lambda_sg`, `rds_sg` and the port are the places to look (step 3). The TCP check of step 5 tests exactly this |
| `401` with a token that seems valid | The token is expired (60 minutes), or it comes from an old user pool. After a destroy and an apply, the pool and the client ID change, so the sign-up and the token exchange are repeated |
| `4 characters` for the token | The code was already used or expired. A new login gives a new code (step 6, Test 4) |
| `ERROR: pip's dependency resolver does not currently take into account all the packages that are installed` during the build | `pip` runs in a Python that has `botocore` installed, and `python-dateutil` 3 conflicts with it. The pin `python-dateutil<3` and a virtual environment remove the message. It does not affect the zip |
| `Saved plan is stale` | `build.sh` ran after the plan, or the plan file was already applied. A new `tf plan -out=...` and the apply of that new file solve it |
| `tf plan` shows `0 to add, 4 to change` instead of 26 to add | The stack still exists. This is correct, see section 6 |

## 8. Cost and cleanup

No new resource, so no new cost. The database from step 4 is still the costly part, and it runs from the apply until the destroy. `tf destroy` ends every session. The tables and the demo data disappear with the database, and `init_db` recreates them in seconds after the next apply. The destroy of the network can take a long time (see step 5), and the terminal can stay open meanwhile.

## 9. What to remember

- A function in a zip needs its **own** libraries. An empty `requirements.txt` means no `pg8000`.
- A `LEFT JOIN` keeps the tutorials without ratings, and `COUNT(r.stars)` gives them `0`.
- `AVG` returns a `Decimal` and the database returns a `datetime`. JSON writes neither, so `json_response` converts them.
- Behind API Gateway a function returns `statusCode`, `headers` and a **string** body. `init_db`, called by the CLI, returns a plain dictionary.
- Demo rows get no fixed `id`, so the `SERIAL` counter stays correct. Fixed UUIDs are used only for the demo users.
- `IF NOT EXISTS`, `WHERE NOT EXISTS` and `ON CONFLICT DO NOTHING` make `init_db` safe to run twice.
- After a destroy the tables are empty and the users are gone. `init_db` and a new sign-up come first.
- `python-dateutil<3` keeps the zip from shadowing the libraries of the Lambda runtime.
- `py_compile` finds syntax errors, but not a shell line pasted into a file. `head`, `grep` and the line count do.

## 10. Next step

Step 9 adds `POST /tutorials`. It extends `shared/db.py` with `ensure_user()`, which inserts the logged-in user into `users` the first time that user writes something, and it makes `create_tutorial` real. It also adds an integration, a route with the JWT authorizer and a permission in `api_gateway.tf`. That brings the project to **29 resources**. Step 10 adds the rating and the last three resources, so the backend ends at **32 resources**. The tests use `curl` with a token.
