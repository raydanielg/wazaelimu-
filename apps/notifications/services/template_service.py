import hashlib
import string
from html import escape

from django.utils import timezone

from apps.notifications.exceptions import NotificationConflictError, NotificationValidationError
from apps.notifications.models import NotificationTemplateVersion
from apps.notifications.validators.template_security import validate_safe_html


class TemplateService:
    def variables(self, text):
        return {f for _, f, _, _ in string.Formatter().parse(text) if f}

    def validate(self, template_text, schema):
        declared = set(schema.get("required", [])) | set(schema.get("optional", []))
        used = self.variables(template_text)
        missing = set(schema.get("required", [])) - declared
        unknown = used - declared
        if missing or unknown:
            raise NotificationValidationError(
                "Template variables are invalid.",
                details={"missing": sorted(missing), "unknown": sorted(unknown)},
            )

    def render(self, version, context):
        schema = version.variable_schema or {}
        required = set(schema.get("required", []))
        missing = [x for x in required if x not in context]
        if missing:
            raise NotificationValidationError(
                "Required template variables are missing.", details={"fields": missing}
            )
        allowed = set(schema.get("required", [])) | set(schema.get("optional", []))
        safe = {k: str(context.get(k, "")) for k in allowed}
        try:
            text = version.body_text_template.format(**safe)
            title = (
                (version.title_template or version.subject_template).format(**safe)
                if (version.title_template or version.subject_template)
                else ""
            )
            html = (
                version.body_html_template.format(**{k: escape(v) for k, v in safe.items()})
                if version.body_html_template
                else ""
            )
        except (KeyError, ValueError) as e:
            raise NotificationValidationError("Template rendering failed.") from e
        if version.channel == "sms" and len(text) > 480:
            raise NotificationValidationError("SMS template exceeds maximum safe length.")
        return {"title": title, "text": text, "html": html}

    def create_version(self, template, data, actor=None):
        n = (template.current_version or 0) + 1
        text = data.get("body_text_template", "")
        self.validate(text, data.get("variable_schema") or {})
        validate_safe_html(data.get("body_html_template", ""))
        digest = hashlib.sha256(
            (
                text
                + (data.get("body_html_template") or "")
                + (data.get("title_template") or "")
                + (data.get("subject_template") or "")
            ).encode()
        ).hexdigest()
        return NotificationTemplateVersion.objects.create(
            template=template,
            version_number=n,
            locale=data.get("locale", "en"),
            channel=data["channel"],
            subject_template=data.get("subject_template", ""),
            title_template=data.get("title_template", ""),
            body_text_template=text,
            body_html_template=data.get("body_html_template", ""),
            variable_schema=data.get("variable_schema") or {},
            content_hash=digest,
            approved_by=actor,
        )

    def publish(self, version, actor):
        if version.status == "published":
            return version
        if version.template.status == "retired":
            raise NotificationConflictError("Retired templates cannot be published.")
        NotificationTemplateVersion.objects.filter(
            template=version.template,
            locale=version.locale,
            channel=version.channel,
            status="published",
        ).update(status="retired")
        version.status = "published"
        version.published_at = timezone.now()
        version.approved_by = actor
        version.save()
        version.template.status = "published"
        version.template.current_version = version.version_number
        version.template.updated_by = actor
        version.template.save()
        return version

    def resolve(self, event_code, category, locale, channel):
        from apps.notifications.models import NotificationTemplate

        t = (
            NotificationTemplate.objects.filter(
                category=category, owning_module=event_code.split(".")[0], status="published"
            ).first()
            or NotificationTemplate.objects.filter(category=category, status="published").first()
        )
        if not t:
            return None, None
        qs = t.versions.filter(status="published", channel=channel)
        v = qs.filter(locale=locale).first() or qs.filter(locale="en").first()
        return t, v
