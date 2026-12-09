import json
import sys
import types
from datetime import datetime, time
from pathlib import Path

import pytest

from training.store_view import slide_train as st

NAMES = ["original145", "sourcream150", "cheese145", "hot160"]
SMI_OK = "32607, 1000\n"  # 30.9 GB free


def fake_modules(monkeypatch, names=None, total_bytes=32 * 1024**3):
    calls = {"train": [], "fraction": [], "loaded": []}
    names = NAMES if names is None else names

    class FakeYOLO:
        def __init__(self, path):
            calls["loaded"].append(str(path))
            self.names = dict(enumerate(names))

        def train(self, **kw):
            calls["train"].append(kw)
            weights = Path(kw["project"]) / kw["name"] / "weights"
            weights.mkdir(parents=True, exist_ok=True)
            (weights / "best.pt").write_bytes(b"best")
            (weights / "last.pt").write_bytes(b"last")

    cuda = types.SimpleNamespace(
        set_per_process_memory_fraction=lambda f: calls["fraction"].append(f),
        get_device_properties=lambda i: types.SimpleNamespace(total_memory=total_bytes),
    )
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(cuda=cuda))
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    return calls


def make_data(tmp_path, names=None):
    names = NAMES if names is None else names
    rows = "".join(f"  {i}: {n}\n" for i, n in enumerate(names))
    p = tmp_path / "data.yaml"
    p.write_text(f"path: {tmp_path}\ntrain: images/train\nval: images/val\nnames:\n{rows}")
    return p


def run(tmp_path, *extra, smi=SMI_OK, now=datetime(2026, 11, 29, 22, 30)):
    argv = ["--data", str(make_data(tmp_path)), "--base", str(tmp_path / "v3.pt"), "--out", str(tmp_path / "out")]
    return st.main(argv + list(extra), now=now, smi=lambda: smi)


def test_free_gb_reads_nvidia_smi():
    assert st.free_gb("32607, 13972") == 18.2
    assert st.free_gb("32607, 13972\n32607, 0\n") == 18.2  # GPU 0 only


def test_hours_left_is_the_next_occurrence_minus_the_margin():
    assert st.hours_left(datetime(2026, 11, 29, 22, 30), time(5, 30), 4) == 4
    assert st.hours_left(datetime(2026, 11, 29, 22, 30), time(5, 30), 10) == pytest.approx(7 - 0.75)
    assert st.hours_left(datetime(2026, 11, 30, 1, 0), time(5, 30), 10) == pytest.approx(4.5 - 0.75)


def test_no_time_left_after_the_deadline():
    assert st.hours_left(datetime(2026, 11, 30, 5, 0), time(5, 30), 4) == 0
    assert st.hours_left(datetime(2026, 11, 30, 5, 10), time(5, 30), 4) == 0


def test_a_busy_gpu_pauses_with_exit_3(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, smi="32607, 20607\n")  # 12 GB free, 18 needed
    assert e.value.code == st.GPU_BUSY_EXIT == 3
    assert calls["train"] == []
    info = json.loads((tmp_path / "out" / "train.json").read_text())
    assert info["free_gb"] == 11.7
    assert info["reason"]


def test_no_time_left_exits_3_without_training(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, now=datetime(2026, 11, 30, 5, 10))
    assert e.value.code == 3
    assert calls["train"] == []
    assert "reason" in json.loads((tmp_path / "out" / "train.json").read_text())


@pytest.mark.parametrize("now", [datetime(2026, 11, 30, 1, 0), datetime(2026, 11, 30, 4, 30)])
def test_less_than_the_full_hours_left_pauses_with_exit_3(tmp_path, monkeypatch, now):
    """R58: 3.75 h left at 01:00, 0.25 h at 04:30: a short run would most likely fail gate C and move the anchor."""
    calls = fake_modules(monkeypatch)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, now=now)  # --min-hours defaults to --hours (4)
    assert e.value.code == 3
    assert calls["train"] == []
    info = json.loads((tmp_path / "out" / "train.json").read_text())
    assert "4 h needed" in info["reason"] and info["hours"] < 4


def test_a_lower_min_hours_trains_with_the_hours_left(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    assert run(tmp_path, "--min-hours", "3", now=datetime(2026, 11, 30, 1, 0)) == 0
    assert calls["train"][0]["time"] == pytest.approx(3.75)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, "--min-hours", "3", now=datetime(2026, 11, 30, 2, 0))  # 2.75 h left
    assert e.value.code == 3


def test_training_never_jitters_hue_or_saturation(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    assert run(tmp_path) == 0
    (kw,) = calls["train"]
    assert kw["hsv_h"] == 0.0 and kw["hsv_s"] == 0.0 and kw["imgsz"] == 1280
    assert kw["seed"] == 0 and kw["deterministic"] is True and kw["workers"] == 8
    assert kw["batch"] == 8 and kw["plots"] is False and kw["name"] == "train" and kw["exist_ok"] is True
    assert kw["time"] == 4  # capped by --hours (7 h to the deadline minus the margin is more)
    assert calls["fraction"] == [0.5]  # 16 GB of 32
    assert (tmp_path / "out" / "slide.pt").read_bytes() == b"best"
    info = json.loads((tmp_path / "out" / "train.json").read_text())
    assert {"hours", "epochs", "batch", "names", "base", "free_gb"} <= set(info)
    assert info["names"] == NAMES and info["batch"] == 8 and info["free_gb"] == 30.9


def test_last_pt_is_used_when_there_is_no_best(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    yolo = sys.modules["ultralytics"].YOLO
    original = yolo.train

    def only_last(self, **kw):
        original(self, **kw)
        (Path(kw["project"]) / kw["name"] / "weights" / "best.pt").unlink()

    monkeypatch.setattr(yolo, "train", only_last)
    out = st.train(make_data(tmp_path), tmp_path / "v3.pt", tmp_path / "out", 1.0, 64.0)
    assert out.read_bytes() == b"last"
    assert calls["fraction"] == [1.0]  # never above 1


def test_names_must_match_the_base_weights(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch, names=["a", "b", "c", "d"])
    with pytest.raises(SystemExit) as e:
        run(tmp_path)
    assert e.value.code == st.NAMES_DIFFER_EXIT == 2
    assert calls["train"] == []


def test_names_subcommand_writes_the_base_class_order(tmp_path, monkeypatch):
    fake_modules(monkeypatch)
    out = tmp_path / "names.json"
    assert st.main(["names", "--base", str(tmp_path / "v3.pt"), "--out", str(out)]) == 0
    assert json.loads(out.read_text()) == NAMES


CONFIG_ORDER = ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]
N5_MSG = "classes not in the live weights: bbq150"


def test_choose_base_keeps_the_live_weights_when_they_have_every_class():
    assert st.choose_base(Path("live.pt"), N5, CONFIG_ORDER, None, None) == (Path("live.pt"), N5, None)


def test_choose_base_takes_the_new_class_base_when_a_class_is_missing():
    assert st.choose_base(Path("live.pt"), NAMES, CONFIG_ORDER, Path("base.pt"), N5) == (Path("base.pt"), N5, N5_MSG)


def test_choose_base_compares_classes_as_a_set():
    assert st.choose_base(Path("live.pt"), list(reversed(N5)), CONFIG_ORDER, None, None)[0] == Path("live.pt")


def test_choose_base_refuses_when_no_base_has_the_class():
    with pytest.raises(st.MissingClasses):
        st.choose_base(Path("live.pt"), NAMES, CONFIG_ORDER, Path("base.pt"), NAMES)
    with pytest.raises(st.MissingClasses):
        st.choose_base(Path("live.pt"), NAMES, CONFIG_ORDER, None, None)


def names_args(tmp_path, base):
    return [
        *("names", "--base", str(tmp_path / "v3.pt"), "--out", str(tmp_path / "names.json")),
        *("--classes", ",".join(CONFIG_ORDER), "--new-class-base", str(base)),
        *("--out-base", str(tmp_path / "base.json")),
    ]


def test_names_exits_5_when_the_configured_base_file_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(st, "base_names", lambda path: NAMES)
    missing = tmp_path / "base_bbq150" / "slide.pt"
    with pytest.raises(SystemExit) as e:
        st.main(names_args(tmp_path, missing))
    assert e.value.code == st.DATA_EXIT == 5
    err = capsys.readouterr().err
    assert "bbq150" in err and str(missing) in err and "Traceback" not in err
    assert not (tmp_path / "names.json").exists() and not (tmp_path / "base.json").exists()


def test_names_exits_5_when_no_base_has_the_class(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(st, "base_names", lambda path: NAMES)
    base = tmp_path / "slide.pt"
    base.write_bytes(b"b")
    with pytest.raises(SystemExit) as e:
        st.main(names_args(tmp_path, base))
    assert e.value.code == 5 and "bbq150" in capsys.readouterr().err
    assert not (tmp_path / "names.json").exists()


def test_names_writes_the_chosen_names_and_base(tmp_path, monkeypatch):
    base = tmp_path / "slide.pt"
    base.write_bytes(b"b")
    monkeypatch.setattr(st, "base_names", lambda path: N5 if Path(path) == base else NAMES)
    assert st.main(names_args(tmp_path, base)) == 0
    assert json.loads((tmp_path / "names.json").read_text()) == N5
    assert json.loads((tmp_path / "base.json").read_text()) == {"weights": str(base), "reason": N5_MSG}


def test_names_keeps_the_live_weights_when_they_have_every_class(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "base_names", lambda path: N5)
    assert st.main(names_args(tmp_path, tmp_path / "unused.pt")[:-2] + ["--out-base", str(tmp_path / "b.json")]) == 0
    assert json.loads((tmp_path / "b.json").read_text()) == {"weights": str(tmp_path / "v3.pt"), "reason": None}


def test_a_run_that_raises_keeps_the_checkpoint_it_wrote(tmp_path, monkeypatch):
    fake_modules(monkeypatch)
    yolo = sys.modules["ultralytics"].YOLO

    def crash(self, **kw):
        weights = Path(kw["project"]) / kw["name"] / "weights"
        weights.mkdir(parents=True)
        (weights / "last.pt").write_bytes(b"last")
        (weights.parent / "results.csv").write_text("epoch\n1\n2\n3\n")
        raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr(yolo, "train", crash)
    assert run(tmp_path) == 0
    assert (tmp_path / "out" / "slide.pt").read_bytes() == b"last"
    info = json.loads((tmp_path / "out" / "train.json").read_text())
    assert "CUDA out of memory" in info["stopped_early"]
    assert info["epochs"] == 3


def test_a_run_that_raises_before_any_checkpoint_exits_1(tmp_path, monkeypatch):
    fake_modules(monkeypatch)

    def crash(self, **kw):
        raise RuntimeError("dataloader died")

    monkeypatch.setattr(sys.modules["ultralytics"].YOLO, "train", crash)
    assert run(tmp_path) == 1
    assert not (tmp_path / "out" / "slide.pt").exists()
    assert "dataloader died" in json.loads((tmp_path / "out" / "train.json").read_text())["stopped_early"]


@pytest.mark.parametrize("smi", ["", "\n", "garbage", "32607"])
def test_unreadable_smi_output_exits_1_not_3(tmp_path, monkeypatch, smi):
    calls = fake_modules(monkeypatch)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, smi=smi)
    assert e.value.code == 1
    assert calls["train"] == []
    reason = json.loads((tmp_path / "out" / "train.json").read_text())["reason"]
    assert reason.startswith("cannot read GPU memory: ")


def test_a_missing_nvidia_smi_exits_1(tmp_path, monkeypatch):
    fake_modules(monkeypatch)
    monkeypatch.setattr(st.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("nvidia-smi")))
    argv = ["--data", str(make_data(tmp_path)), "--base", str(tmp_path / "v3.pt"), "--out", str(tmp_path / "out")]
    with pytest.raises(SystemExit) as e:
        st.main(argv, now=datetime(2026, 11, 29, 22, 30))
    assert e.value.code == 1
    assert "cannot read GPU memory" in json.loads((tmp_path / "out" / "train.json").read_text())["reason"]


def test_torch_without_cuda_exits_1(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)

    def no_cuda(i):
        raise RuntimeError("Torch not compiled with CUDA enabled")

    sys.modules["torch"].cuda.get_device_properties = no_cuda
    with pytest.raises(SystemExit) as e:
        run(tmp_path)
    assert e.value.code == 1
    assert calls["train"] == []
    assert "cannot read GPU memory" in json.loads((tmp_path / "out" / "train.json").read_text())["reason"]


N5 = [*NAMES, "bbq150"]


def test_names_match():
    assert st.names_match(N5, NAMES, True) and st.names_match(NAMES, NAMES, False)
    assert not st.names_match(N5, NAMES, False) and not st.names_match(["x", *NAMES], NAMES, True)
    assert st.names_match(NAMES, NAMES[:3], True) and not st.names_match(NAMES, NAMES[:3], False)
    assert st.names_match(NAMES, NAMES, True)


def test_train_exits_2_on_appended_names_without_the_flag_and_trains_with_it(tmp_path, monkeypatch):
    trained = []
    monkeypatch.setattr(st, "base_names", lambda base: NAMES)
    monkeypatch.setattr(
        st, "train_run", lambda *args, **kw: (trained.append(args), (tmp_path / "out" / "slide.pt", None))[1]
    )
    argv = ["--data", str(make_data(tmp_path, N5)), "--base", str(tmp_path / "v3.pt"), "--out", str(tmp_path / "out")]
    now = datetime(2026, 11, 29, 22, 30)
    with pytest.raises(SystemExit) as e:
        st.main(argv, now=now, smi=lambda: SMI_OK)
    assert e.value.code == 2 and trained == []
    assert st.main([*argv, "--allow-appended-classes"], now=now, smi=lambda: SMI_OK) == 0
    assert len(trained) == 1


def test_val_subcommand_writes_the_map_per_class(tmp_path, monkeypatch):
    seen = {}

    class FakeYOLO:
        def __init__(self, path):
            seen["weights"] = str(path)
            self.names = dict(enumerate(N5))

        def val(self, **kw):
            seen["kw"] = kw
            return types.SimpleNamespace(
                box=types.SimpleNamespace(ap50=[0.9, 0.8, 0.7, 0.6, 0.5], ap_class_index=[0, 1, 2, 3, 4])
            )

    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace())
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    out = tmp_path / "val.json"
    assert st.main(["val", "--weights", "w.pt", "--data", "d.yaml", "--out", str(out)]) == 0
    assert json.loads(out.read_text()) == dict(zip(N5, [0.9, 0.8, 0.7, 0.6, 0.5], strict=True))
    assert seen["weights"] == "w.pt" and seen["kw"] == {"data": "d.yaml", "imgsz": 1280, "plots": False}


def test_val_gives_none_to_a_class_with_no_val_instances(tmp_path, monkeypatch):
    class FakeYOLO:
        def __init__(self, path):
            self.names = dict(enumerate(N5))

        def val(self, **kw):
            box = types.SimpleNamespace(ap50=[0.9, 0.8, 0.7, 0.6], ap_class_index=[0, 1, 2, 3])
            return types.SimpleNamespace(box=box)

    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace())
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    out = tmp_path / "val.json"
    assert st.main(["val", "--weights", "w.pt", "--data", "d.yaml", "--out", str(out)]) == 0
    scores = json.loads(out.read_text())
    assert list(scores) == N5
    assert scores == {**dict(zip(NAMES, [0.9, 0.8, 0.7, 0.6], strict=True)), "bbq150": None}


def test_val_maps_scores_by_class_index_not_by_position(tmp_path, monkeypatch):
    class FakeYOLO:
        def __init__(self, path):
            self.names = dict(enumerate(N5))

        def val(self, **kw):
            box = types.SimpleNamespace(ap50=[0.5, 0.9], ap_class_index=[4, 0])
            return types.SimpleNamespace(box=box)

    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace())
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    out = tmp_path / "val.json"
    st.main(["val", "--weights", "w.pt", "--data", "d.yaml", "--out", str(out)])
    assert json.loads(out.read_text()) == {
        "original145": 0.9,
        "sourcream150": None,
        "cheese145": None,
        "hot160": None,
        "bbq150": 0.5,
    }


def test_the_seed_defaults_to_0_and_reaches_the_trainer_and_train_json(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    assert run(tmp_path) == 0
    assert calls["train"][0]["seed"] == 0
    assert json.loads((tmp_path / "out" / "train.json").read_text())["seed"] == 0
    assert run(tmp_path, "--seed", "3") == 0
    assert calls["train"][1]["seed"] == 3
    assert json.loads((tmp_path / "out" / "train.json").read_text())["seed"] == 3


def test_a_paused_run_still_records_its_seed(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, "--seed", "5", smi="32607, 20607\n")  # 12 GB free, 18 needed
    assert e.value.code == 3 and calls["train"] == []
    assert json.loads((tmp_path / "out" / "train.json").read_text())["seed"] == 5
