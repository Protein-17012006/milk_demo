"""Shared fixtures. `aws` gives a test fake S3 and DynamoDB (moto) with the hub's table layout. Every test runs with a
made-up AWS profile: it neither needs nor sees the one of the machine."""

import pytest

REGION = "us-east-1"
BUCKET = "milk-test-bucket"
TABLE = "milk-test-captures"


@pytest.fixture(scope="session", autouse=True)
def _made_up_profile(tmp_path_factory):
    """Code under test asks for the profile `default`; GitHub's machine has none, a developer's has real keys."""
    folder = tmp_path_factory.mktemp("aws-profile")
    (folder / "config").write_text("[default]\nregion = us-east-1\n", encoding="utf-8")
    keys = "[default]\naws_access_key_id = testing\naws_secret_access_key = testing\n"
    (folder / "credentials").write_text(keys, encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("AWS_CONFIG_FILE", str(folder / "config"))
        patch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(folder / "credentials"))
        yield


@pytest.fixture
def aws(monkeypatch):
    # Fake credentials, so nothing can reach a real account even if moto were bypassed.
    for key, value in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": REGION,
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    import boto3
    from moto import mock_aws

    with mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET)
        dynamodb = boto3.resource("dynamodb", region_name=REGION)
        table = dynamodb.create_table(
            TableName=TABLE,
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[
                {"AttributeName": "camera_id", "AttributeType": "S"},
                {"AttributeName": "capture_id", "AttributeType": "S"},
            ],
            KeySchema=[
                {"AttributeName": "camera_id", "KeyType": "HASH"},
                {"AttributeName": "capture_id", "KeyType": "RANGE"},
            ],
        )
        yield s3, table
