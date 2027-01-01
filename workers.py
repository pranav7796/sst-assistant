"""Local S3/SQS pilot for reviewed handbook exports only. No implicit AWS account access."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import boto3
from kazoo.client import KazooClient

import hybrid
import prepare_policy
from database import connect

BUCKET = "sst-handbook"
QUEUE = "sst-imports"
DEAD_LETTER = QUEUE + "-dlq"
MAX_RECEIVES = 3
LEASE = 600


def client(service):
    return boto3.client(service, endpoint_url="http://127.0.0.1:5001",region_name="us-east-1",
                        aws_access_key_id="local", aws_secret_access_key="local")


def key(digest):
    return f"raw/{digest[:2]}/{digest[2:4]}/{digest}.pdf"


def submit(pdf, queue, historical):
    data = Path(pdf).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    s3 = client("s3")
    if BUCKET not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
        s3.create_bucket(Bucket=BUCKET)
    s3.put_object(Bucket=BUCKET,Key=key(digest),Body=data)
    with connect() as db:
        db.execute(hybrid.SCHEMA.read_text())
        job = db.execute("INSERT INTO sst_imports(digest) VALUES (%s) RETURNING sequence",
                         (digest,)).fetchone()["sequence"]
    if not historical:
        queue.send_message(QueueUrl=queue_url(queue),MessageBody=str(job))
    print(f"Registered job {job} for {key(digest)}")


def process(job):
    from app import model
    from psycopg import IsolationLevel
    with connect() as db:
        db.isolation_level = IsolationLevel.READ_COMMITTED
        row = db.execute("SELECT * FROM sst_imports WHERE sequence=%s FOR UPDATE",(job,)).fetchone()
        if not row or row["state"] != "pending":
            return
        digest = row["digest"]
        data = client("s3").get_object(Bucket=BUCKET,Key=key(digest))["Body"].read()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("Object digest mismatch")
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(data)
            f.flush()
            pages = prepare_policy.prepare(f.name)
        pages = {int(n):p for n,p in pages.items()}
        if pages != hybrid.handbook.pages():
            raise ValueError("Review the new edition and update the citation reader before activation")
        hybrid.publish(pages,model(),job=job,db=db)


def queue_url(queue):
    """Configure broker-side retries on both new and existing local queues."""
    dead = queue.create_queue(QueueName=DEAD_LETTER)["QueueUrl"]
    arn = queue.get_queue_attributes(QueueUrl=dead, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    endpoint = queue.create_queue(QueueName=QUEUE)["QueueUrl"]
    policy = {"deadLetterTargetArn": arn, "maxReceiveCount": str(MAX_RECEIVES)}
    queue.set_queue_attributes(QueueUrl=endpoint, Attributes={"RedrivePolicy": json.dumps(policy)})
    return endpoint


def consume(queue):
    endpoint = queue_url(queue)
    for message in queue.receive_message(QueueUrl=endpoint,WaitTimeSeconds=5,
                                         VisibilityTimeout=LEASE).get("Messages",[]):
        process(int(message["Body"]))
        queue.delete_message(QueueUrl=endpoint,ReceiptHandle=message["ReceiptHandle"])


def backfill():
    zk = KazooClient(hosts="127.0.0.1:2181")
    zk.start(timeout=10)
    try:
        with connect() as db:
            jobs = db.execute("SELECT sequence FROM sst_imports WHERE state='pending'").fetchall()
        for row in jobs:
            job = row["sequence"]
            lock = zk.Lock(f"/sst/backfill/{job}")
            if lock.acquire(blocking=False):
                try:
                    process(job)
                finally:
                    lock.release()
    finally:
        zk.stop()
        zk.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action",choices=["submit","archive","consume","backfill"])
    cli.add_argument("pdf",nargs="?")
    args = cli.parse_args()
    if args.action == "backfill":
        backfill()
    elif args.action == "consume":
        consume(client("sqs"))
    else:
        submit(args.pdf,client("sqs"),args.action=="archive")
