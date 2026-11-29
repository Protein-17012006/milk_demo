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


def _resources() -> dict:
    text = (ROOT / "infra" / "backend.yaml").read_text(encoding="utf-8")
    return yaml.load(text, Loader=_CloudFormationLoader)["Resources"]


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
