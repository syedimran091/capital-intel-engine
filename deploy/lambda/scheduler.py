"""EventBridge-triggered Lambda: reads seed URLs from S3 and queues them on the API.

Standard library + boto3 only (boto3 ships with the Lambda runtime), so no layer needed.
"""

import json
import os
import urllib.request

import boto3

BATCH = 100  # matches the API's max per request


def _seed_urls() -> list[str]:
    obj = boto3.client("s3").get_object(Bucket=os.environ["SEED_BUCKET"], Key=os.environ.get("SEED_KEY", "seeds.txt"))
    lines = obj["Body"].read().decode().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def _post(urls: list[str]) -> int:
    req = urllib.request.Request(
        os.environ["API_URL"].rstrip("/") + "/sources",
        data=json.dumps({"urls": urls}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def handler(event, context):
    urls = _seed_urls()
    statuses = [_post(urls[i : i + BATCH]) for i in range(0, len(urls), BATCH)]
    return {"queued": len(urls), "batches": len(statuses), "statuses": statuses}
