"""The tests run the same on a machine with no AWS profile (GitHub) and on one that has a real one."""

import boto3


def test_the_default_profile_of_a_test_is_a_made_up_one():
    assert boto3.Session(profile_name="default").get_credentials().access_key == "testing"
