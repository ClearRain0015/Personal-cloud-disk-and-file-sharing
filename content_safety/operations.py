from django import forms
from django.contrib import admin

from audit.models import Event
from audit.services import record

from .models import Rule, normalize


class RuleForm(forms.ModelForm):
    extra_keywords = forms.CharField(
        label="批量添加关键词", required=False, widget=forms.Textarea,
        help_text="每行一个，沿用本条关键词的处理方式。已存在的关键词保留原设置。",
    )

    class Meta:
        model = Rule
        fields = "__all__"

    def clean_extra_keywords(self):
        words = {normalize(line).strip() for line in self.cleaned_data["extra_keywords"].splitlines()}
        words.discard("")
        if words and self.cleaned_data.get("kind") != Rule.Kind.KEYWORD:
            raise forms.ValidationError("批量添加只适用于关键词。")
        if len(words) > 500 or any(len(word) > 180 for word in words):
            raise forms.ValidationError("每次最多 500 条，每条最多 180 字符。")
        return words


class RuleAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "value", "action", "enabled")
    list_filter = ("enabled", "kind", "action")
    form = RuleForm

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        record(request, Event.CONTENT_RULE, object_type="rule", object_id=obj.pk)
        for word in sorted(form.cleaned_data["extra_keywords"]):
            rule, created = Rule.objects.get_or_create(kind=Rule.Kind.KEYWORD, value=word,
                                                       defaults={"action": obj.action, "enabled": obj.enabled})
            if created:
                record(request, Event.CONTENT_RULE, object_type="rule", object_id=rule.pk)
