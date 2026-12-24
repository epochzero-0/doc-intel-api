"""Stops a run when the OpenAI account is out of credits. OpenAI sends that as a 429, the same status as a rate limit,
so the client would retry it."""
import openai

CODES = {"credit_balance_exhausted", "insufficient_quota"}
MESSAGE = ("STOPPED: the OpenAI account has no credits left. The question it stopped on is not in the log. "
           "Top up, then run the same command again to carry on.")


class CreditStop:
    """Wrap every client with one of these; .out turns True on the first out-of-credits reply."""

    def __init__(self):
        self.out = False

    def _check(self, response):
        if response.status_code != 429:
            return
        response.read()
        try:
            error = response.json()["error"]
            found = {error.get("code"), error.get("type")} & CODES
        except (ValueError, KeyError, TypeError, AttributeError):
            return
        if found:
            self.out = True
            response.headers["x-should-retry"] = "false"  # the client obeys this header over the status

    def wrap(self, client: openai.OpenAI) -> openai.OpenAI:
        """The same client, timeout and retries, minus retries on this one error."""
        return client.with_options(http_client=openai.DefaultHttpxClient(event_hooks={"response": [self._check]}))
