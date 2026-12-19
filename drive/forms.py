from django import forms

from .models import Folder
from .validators import file_name


class NameForm(forms.Form):
    name = forms.CharField(label="名称", max_length=180)

    def clean_name(self):
        name, _ = file_name(self.cleaned_data["name"])
        return name


class UploadForm(forms.Form):
    file = forms.FileField(label="文件", max_length=180)
    confirm_executable = forms.BooleanField(required=False, label="上传 EXE 时确认文件来源可信")


class MoveForm(forms.Form):
    folder = forms.ModelChoiceField(queryset=Folder.objects.none(), widget=forms.HiddenInput)

    def __init__(self, owner, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["folder"].queryset = Folder.objects.filter(owner=owner)
