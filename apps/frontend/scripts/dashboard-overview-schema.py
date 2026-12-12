"""Export the dashboard overview operation without starting the API or Firestore."""

import json
import sys

from fastapi.openapi.utils import get_openapi

from wealthfolio_api.reporting.routes import routes


def main():
    path = "/api/v1/dashboard/overview"
    operation = next(route for route in routes.routes if route.path == path)
    # Generate only the selected route so unrelated operations cannot cause drift.
    schema = get_openapi(title="Dashboard overview", version="1", routes=[operation])
    json.dump(schema, sys.stdout, sort_keys=True)


if __name__ == "__main__":
    main()
