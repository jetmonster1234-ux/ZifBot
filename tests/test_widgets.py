import concurrent.futures

from zifbot.panel import widgets


class FakeWidget:
    """Runs after() callbacks at once, like a Tk widget whose loop is turning."""

    def winfo_exists(self):
        return True

    def after(self, _milliseconds, callback, *arguments):
        callback(*arguments)


def test_cancelled_future_goes_to_the_error_callback():
    future: concurrent.futures.Future = concurrent.futures.Future()
    future.cancel()
    errors = []
    widgets.when_done(FakeWidget(), future, lambda result: None, errors.append)
    assert len(errors) == 1 and isinstance(errors[0], widgets.BotStoppedError)


def test_result_and_error_callbacks():
    done: concurrent.futures.Future = concurrent.futures.Future()
    done.set_result(3)
    failed: concurrent.futures.Future = concurrent.futures.Future()
    failed.set_exception(RuntimeError("boom"))
    results, errors = [], []
    widgets.when_done(FakeWidget(), done, results.append, errors.append)
    widgets.when_done(FakeWidget(), failed, results.append, errors.append)
    assert results == [3] and str(errors[0]) == "boom"
