"""Swagger con cookies y envio automatico del CSRF del mismo origen."""

from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

INTERCEPTOR = r"""
requestInterceptor: function(request) {
    const url = new URL(request.url, window.location.href);
    const privadas = ["/auth/refresh", "/auth/logout"];
    if (url.origin === window.location.origin &&
        (request.method || "GET").toUpperCase() === "POST" && privadas.includes(url.pathname)) {
        const cookie = document.cookie.split("; ").find(c => c.startsWith("csrf_token="));
        if (cookie) {
            request.headers = request.headers || {};
            request.headers["X-CSRF-Token"] = decodeURIComponent(cookie.substring(11));
            request.body = "null";
        }
    }
    return request;
},
"""


def documentacion_swagger(openapi_url: str) -> HTMLResponse:
    pagina = get_swagger_ui_html(
        openapi_url=openapi_url,
        title="API de concesionaria - Swagger UI",
        swagger_ui_parameters={"withCredentials": True},
    )
    html = pagina.body.decode().replace(
        "const ui = SwaggerUIBundle({", "const ui = SwaggerUIBundle({" + INTERCEPTOR
    )
    return HTMLResponse(html)
