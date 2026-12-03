"""A stand-in for requests.request that answers from a table of routes and records every call."""

BASE_URL = "http://api.test"


class FakeResponse:
    """The parts of requests.Response that api_client reads."""

    def __init__(self, status_code, body=None):
        """Keep the status code and the JSON body (None means the body is not JSON)."""
        self.status_code = status_code
        self.body = body

    def json(self):
        """Return the body, or fail the way requests does when the body is not JSON."""
        if self.body is None:
            raise ValueError("The response body is not JSON.")
        return self.body


class FakeApi:
    """Called like requests.request; each route is a function from query params to a response."""

    def __init__(self):
        """Start with no routes and no recorded calls."""
        self.routes = {}
        self.calls = []

    def add(self, method, path, status_code, body=None):
        """Answer METHOD /api/v1<path> with this status code and JSON body."""
        response = FakeResponse(status_code, body)
        self.routes[(method, path)] = lambda params: response

    def add_answer(self, method, path, answer):
        """Answer METHOD /api/v1<path> by calling answer(params)."""
        self.routes[(method, path)] = answer

    def add_error(self, method, path, error):
        """Raise this requests exception for METHOD /api/v1<path>."""

        def answer(params):
            raise error

        self.routes[(method, path)] = answer

    def paths(self):
        """Return the paths that were requested, in order."""
        return [call["path"] for call in self.calls]

    def __call__(self, method, url, headers=None, json=None, params=None, timeout=None):
        """Record the request and return the route's answer, or 404 for unknown routes."""
        path = url.removeprefix(BASE_URL + "/api/v1")
        self.calls.append(
            {"method": method, "url": url, "path": path, "headers": headers,
             "json": json, "params": params, "timeout": timeout}
        )
        answer = self.routes.get((method, path))
        if answer is None:
            return FakeResponse(404, {"detail": "Not Found"})
        return answer(params)
