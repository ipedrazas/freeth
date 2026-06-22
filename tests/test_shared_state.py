import libcst as cst

from freeth.analyzer.shared_state import SharedState


def _state(src: str) -> SharedState:
    return SharedState.build(cst.parse_module(src))


def test_global_decl_is_module_global_high():
    s = _state("g = 0\ndef f():\n    global g\n    g = g + 1\n")
    c = s.classify_name("g")
    assert c is not None and c.scope == "module_global" and c.confidence == "high"


def test_module_level_assign_medium():
    s = _state("g = 0\ndef f():\n    return g\n")
    c = s.classify_name("g")
    assert c is not None and c.scope == "module_global" and c.confidence == "medium"


def test_thread_arg_classified():
    s = _state("def f(x): pass\n")
    s.thread_arg_names = {"box"}
    c = s.classify_name("box")
    assert c is not None and c.scope == "thread_arg"


def test_local_not_shared():
    s = _state("def f():\n    local = 0\n    local += 1\n")
    assert s.classify_name("local") is None


def test_class_attr_vs_instance_attr():
    s = _state("class C:\n    shared = {}\n    def __init__(self):\n        self.mine = 0\n")
    ca = s.classify_self_attr("shared")
    ia = s.classify_self_attr("mine")
    assert ca is not None and ca.scope == "class_attr"
    assert ia is not None and ia.scope == "instance_attr"


def test_lock_detection():
    s = _state(
        "import threading\n"
        "class C:\n"
        "    def __init__(self):\n"
        "        self._lock = threading.Lock()\n"
    )
    assert "_lock" in s.lock_attr_names


def test_closure_capture():
    s = _state(
        "def outer():\n    acc = 0\n    def inner():\n        return acc\n    return inner\n"
    )
    c = s.classify_name("acc", enclosing_funcs=("outer", "inner"), innermost_is_thread_target=True)
    assert c is not None and c.scope == "closure_capture"


def test_written_elsewhere():
    s = _state("g = 0\ndef f():\n    global g\n    g = g + 1\n")
    c = s.classify_name("g")
    assert c.written_elsewhere is True  # assigned at module level and in f
