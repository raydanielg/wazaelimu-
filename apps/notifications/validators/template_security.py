from html.parser import HTMLParser
from urllib.parse import urlparse

from apps.notifications.exceptions import NotificationValidationError

ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "em",
    "b",
    "i",
    "u",
    "ul",
    "ol",
    "li",
    "a",
    "span",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "div",
    "h1",
    "h2",
    "h3",
}
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title"},
    "span": {"class"},
    "div": {"class"},
    "td": {"colspan"},
    "th": {"colspan"},
}
SAFE_CLASS_PREFIXES = ("text-", "notification-")


class SafeHTMLValidator(HTMLParser):
    def __init__(self):
        super().__init__()
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED_TAGS:
            self.errors.append(f"tag:{tag}")
            return
        allowed = ALLOWED_ATTRIBUTES.get(tag, set())
        for name, value in attrs:
            if name not in allowed:
                self.errors.append(f"attribute:{tag}.{name}")
            elif name == "href":
                parsed = urlparse(value)
                if parsed.scheme not in {"https", "http", "mailto"}:
                    self.errors.append("unsafe_href")
            elif name == "class" and not any(str(value).startswith(x) for x in SAFE_CLASS_PREFIXES):
                self.errors.append("unsafe_class")


def validate_safe_html(html):
    parser = SafeHTMLValidator()
    parser.feed(html or "")
    if parser.errors:
        raise NotificationValidationError(
            "Unsafe HTML template content.", details={"problems": sorted(set(parser.errors))}
        )
