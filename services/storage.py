"""Local polling uses SQLite. In Lambda the worker uses DynamoDB and private S3."""
import json
import os
import sqlite3
import time
from pathlib import Path


class LocalStore:
    def __init__(self):
        self.sessions = {}

    def load(self, key):
        return self.sessions.get(key, {})

    def save(self, key, state):
        if len(self.sessions) >= 256:
            now = time.time()
            self.sessions = {k: v for k, v in self.sessions.items() if v["expires"] > now}
        self.sessions[key] = state

    def archive(self, user_id, update_id, text, images):
        path = Path("local-data")
        path.mkdir(mode=0o700, exist_ok=True)
        with sqlite3.connect(path / "fal.sqlite3") as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS fortunes (id INTEGER PRIMARY KEY, user_id INTEGER, text TEXT)")
            conn.execute("CREATE TABLE IF NOT EXISTS photos (id INTEGER, position INTEGER, image BLOB, PRIMARY KEY(id, position))")
            conn.execute("INSERT OR REPLACE INTO fortunes VALUES (?,?,?)", (update_id, user_id, text))
            conn.executemany("INSERT OR REPLACE INTO photos VALUES (?,?,?)",
                             [(update_id, i, data) for i, data in enumerate(images)])


class CloudStore:
    def __init__(self):
        import boto3
        self.s3 = boto3.client("s3")
        self.ddb = boto3.client("dynamodb")
        self.table = os.environ["BOT_TABLE"]
        self.bucket = os.environ["BOT_BUCKET"]

    def load(self, key):
        response = self.ddb.get_item(TableName=self.table, Key={"pk": {"S": key}}, ConsistentRead=True)
        return json.loads(response.get("Item", {}).get("data", {}).get("S", "{}"))

    def save(self, key, state):
        self.ddb.put_item(TableName=self.table, Item={
            "pk": {"S": key}, "data": {"S": json.dumps(state)},
            "expires": {"N": str(state["expires"])}})

    def archive(self, user_id, update_id, text, images):
        keys = []
        try:
            for i, data in enumerate(images):
                key = f"photos/{user_id}/{update_id}/{i}.jpg"
                self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="image/jpeg")
                keys.append(key)
        except Exception:
            for key in keys:
                self.s3.delete_object(Bucket=self.bucket, Key=key)
            raise
        self.ddb.put_item(TableName=self.table, Item={
            "pk": {"S": f"fortune#{user_id}#{update_id}"},
            "user_id": {"N": str(user_id)}, "created": {"N": str(int(time.time()))},
            "fortune_text": {"S": text}, "images": {"L": [{"S": k} for k in keys]}})
