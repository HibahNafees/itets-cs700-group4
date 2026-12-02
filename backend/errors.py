"""Uniform JSON errors: every error body is {"error": "<code>", "message": "<plain sentence>"}."""
from flask import jsonify, request


class ApiError(Exception):
    def __init__(self, status, code, message, **extra):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def error_response(status, code, message, **extra):
    resp = jsonify({"error": code, "message": message, **extra})
    resp.status_code = status
    return resp


def invalid_fields(fields):
    """400 naming every missing/invalid field: {"error", "message", "fields": {name: problem}}."""
    raise ApiError(400, "invalid_input", "Missing or invalid fields: " + ", ".join(fields) + ".", fields=fields)


def json_body():
    """The request's JSON object, or 400. (Non-JSON Content-Type was already refused with 415 in app.py.)"""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_input", "The request body must be a JSON object.")
    return body


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _api_error(e):
        return error_response(e.status, e.code, e.message, **e.extra)

    @app.errorhandler(404)
    def _not_found(_e):
        return error_response(404, "not_found", "The requested resource was not found.")

    @app.errorhandler(405)
    def _method(_e):
        return error_response(405, "method_not_allowed", "This method is not allowed for this address.")

    @app.errorhandler(Exception)
    def _unexpected(e):
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return error_response(e.code, "http_error", e.description or e.name)
        app.logger.exception("Unhandled error")
        return error_response(500, "internal_error", "Something went wrong on the server. Nothing was changed.")
