import libcst as cst

from freeth.analyzer.thread_graph import ThreadGraph


def _graph(src: str) -> ThreadGraph:
    return ThreadGraph.build(cst.parse_module(src))


def test_thread_target_detected():
    g = _graph("import threading\ndef w(): pass\nthreading.Thread(target=w).start()\n")
    assert g.has_threads
    assert "w" in g.entry_target_names
    assert g.is_reachable("w")


def test_executor_submit_detected():
    g = _graph(
        "from concurrent.futures import ThreadPoolExecutor\n"
        "def job(x): return x\n"
        "ex = ThreadPoolExecutor()\n"
        "ex.submit(job, 1)\n"
    )
    assert g.has_threads
    assert "job" in g.entry_target_names


def test_timer_target_detected():
    g = _graph("import threading\ndef tick(): pass\nthreading.Timer(1.0, tick).start()\n")
    assert "tick" in g.entry_target_names


def test_thread_subclass_run_is_reachable():
    g = _graph(
        "import threading\n"
        "class W(threading.Thread):\n"
        "    def run(self):\n"
        "        self.helper()\n"
        "    def helper(self): pass\n"
    )
    assert g.has_threads
    assert "W" in g.thread_subclasses
    assert g.is_reachable("run")
    assert g.is_reachable("helper")  # one hop from run


def test_reachability_two_hops():
    g = _graph(
        "import threading\n"
        "def a(): b()\n"
        "def b(): c()\n"
        "def c(): pass\n"
        "def d(): pass\n"
        "threading.Thread(target=a).start()\n"
    )
    assert g.is_reachable("a")
    assert g.is_reachable("b")
    assert g.is_reachable("c")
    assert not g.is_reachable("d")


def test_thread_args_recorded():
    g = _graph(
        "import threading\n"
        "def w(box): pass\n"
        "box = [0]\n"
        "threading.Thread(target=w, args=(box,)).start()\n"
    )
    assert "box" in g.thread_arg_names


def test_no_threads():
    g = _graph("x = 1\ndef f(): pass\n")
    assert not g.has_threads
