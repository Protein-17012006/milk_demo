"""Settings of the backend template (infra/backend.yaml) that no Lambda test can see."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class _CloudFormationLoader(yaml.SafeLoader):
    """Reads CloudFormation's short tags (!Ref, !GetAtt, !Sub, ...) as their plain values."""


def _tagged(loader: yaml.SafeLoader, _suffix: str, node: yaml.Node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return loader.construct_mapping(node)


_CloudFormationLoader.add_multi_constructor("!", _tagged)


def load_template(name: str) -> dict:
    return yaml.load((ROOT / "infra" / name).read_text(encoding="utf-8"), Loader=_CloudFormationLoader)


def _template() -> dict:
    return load_template("backend.yaml")


def _resources() -> dict:
    return _template()["Resources"]


def test_an_ingest_message_stays_hidden_for_six_times_the_ingest_timeout():
    # AWS advice for a queue that feeds a Lambda: the visibility timeout at least six times the function's timeout,
    # so a message a slow or throttled run still holds is not handed out again (it was 120 s against 60 s)
    resources = _resources()
    timeout = int(resources["IngestLambda"]["Properties"]["Timeout"])
    assert int(resources["IngestQueue"]["Properties"]["VisibilityTimeout"]) >= 6 * timeout


def test_an_ingest_message_gets_five_tries_before_the_dead_letter_queue():
    # the account runs at most 10 Lambdas at once, so a throttled try is common; with three tries a burst of
    # throttles could send good captures to the dead-letter queue
    redrive = _resources()["IngestQueue"]["Properties"]["RedrivePolicy"]
    assert int(redrive["maxReceiveCount"]) == 5


def test_the_api_function_takes_label_keep_and_label_keep_lost_from_two_parameters_keeping_off():
    # keeping is switched on (LabelKeep "1") only after the measurement and hoang's OK (spec 5.9); the lost-box
    # questions ride with it unless LabelKeepLost is "0"
    template = _template()
    variables = template["Resources"]["ApiLambda"]["Properties"]["Environment"]["Variables"]
    assert (variables["LABEL_KEEP"], variables["LABEL_KEEP_LOST"]) == ("LabelKeep", "LabelKeepLost")
    keep, lost = template["Parameters"]["LabelKeep"], template["Parameters"]["LabelKeepLost"]
    assert (keep["Type"], keep["Default"], keep["AllowedValues"]) == ("String", "0", ["0", "1"])
    assert (lost["Type"], lost["Default"], lost["AllowedValues"]) == ("String", "1", ["0", "1"])
    ingest = template["Resources"]["IngestLambda"]["Properties"]["Environment"]["Variables"]
    assert not {"LABEL_KEEP", "LABEL_KEEP_LOST"} & set(ingest)


def test_the_ingest_function_can_write_to_the_alert_topic():
    # ingest_watch.py tells when a store stops sending captures; without the address or the right it stays silent
    resources = _resources()
    assert resources["IngestLambda"]["Properties"]["Environment"]["Variables"]["ALERT_TOPIC_ARN"] == "AlertTopic"
    (policy,) = resources["LambdaExecutionRole"]["Properties"]["Policies"]
    rights = [s for s in policy["PolicyDocument"]["Statement"] if s["Action"] == "sns:Publish"]
    assert [s["Resource"] for s in rights] == ["AlertTopic"]


def test_every_alarm_tells_the_alert_topic():
    alarms = {k: r["Properties"] for k, r in _resources().items() if r["Type"] == "AWS::CloudWatch::Alarm"}
    assert set(alarms) == {"IngestDlqAlarm", "IngestSilentAlarm", "IngestErrorsAlarm"}
    assert all(a["AlarmActions"] == ["AlertTopic"] and a["OKActions"] == ["AlertTopic"] for a in alarms.values())
    # no datapoint at all is how a stopped schedule looks
    silent = alarms["IngestSilentAlarm"]
    assert silent["TreatMissingData"] == "breaching"
    # the schedule's own count: new captures and the hourly run also call the Lambda, and would hide a stopped tick
    assert (silent["Namespace"], silent["Dimensions"]) == (
        "AWS/Events",
        [{"Name": "RuleName", "Value": "ShelfTickRule"}],
    )
