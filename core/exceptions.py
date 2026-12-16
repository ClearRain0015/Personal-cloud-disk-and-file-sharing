"""Missing and inaccessible resources share the same public outcome."""


class ResourceUnavailable(Exception):
    pass


class FolderUnavailable(ResourceUnavailable):
    def __init__(self):
        super().__init__("找不到该文件夹。")
