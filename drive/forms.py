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


class FolderChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, folder):
        return self.labels.get(folder.pk, folder.name)


class MoveForm(forms.Form):
    folder = FolderChoiceField(label="目标文件夹", queryset=Folder.objects.none(), empty_label=None)

    def __init__(self, owner, *args, **kwargs):
        super().__init__(*args, **kwargs)
        folders = Folder.objects.filter(owner=owner).order_by("name")
        lookup = {folder.pk: folder for folder in folders}

        def path_label(folder):
            names = [folder.name]
            while folder.parent_id:
                folder = lookup[folder.parent_id]
                names.append(folder.name)
            return " / ".join(reversed(names))

        self.fields["folder"].queryset = folders
        self.fields["folder"].labels = {folder.pk: path_label(folder) for folder in lookup.values()}
