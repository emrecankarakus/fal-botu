"""Public function. Only authenticated, size-bounded Telegram updates reach SQS."""
import base64
import hashlib
import hmac
import json
import os

_queue = None


def handler(event, context):
    global _queue
    if event.get("requestContext", {}).get("http", {}).get("method") != "POST":
        return {"statusCode": 405, "body": ""}
    supplied = (event.get("headers") or {}).get("x-telegram-bot-api-secret-token", "")
    if not isinstance(supplied, str) or not 1 <= len(supplied) <= 256 or not hmac.compare_digest(
            hashlib.sha256(supplied.encode()).hexdigest(), os.environ["TOKEN_HASH"]):
        return {"statusCode": 403, "body": ""}
    try:
        body = event.get("body") or ""
        if not isinstance(body, str) or len(body) > 333336:
            return {"statusCode": 413, "body": ""}
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body, validate=True).decode()
        if len(body.encode()) > 250000:
            return {"statusCode": 413, "body": ""}
        update = json.loads(body)
        query = update.get("callback_query")
        msg = query.get("message") if query else update.get("message")
        if not msg or not (query or msg.get("text") or msg.get("photo")):
            return {"statusCode": 200, "body": ""}
        sender = (query or msg)["from"]["id"]
        if any(type(n) is not int for n in (sender, msg["chat"]["id"], update["update_id"])):
            return {"statusCode": 400, "body": ""}
        group = f"{int(msg['chat']['id'])}:{int(sender)}"
        uid = str(int(update["update_id"]))
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return {"statusCode": 400, "body": ""}
    if _queue is None:
        import boto3
        _queue = boto3.client("sqs")
    _queue.send_message(QueueUrl=os.environ["QUEUE_URL"], MessageBody=body,
                        MessageGroupId=group, MessageDeduplicationId=uid)
    return {"statusCode": 200, "body": "ok"}
