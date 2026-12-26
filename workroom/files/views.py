#!/usr/bin/env python3
from workroom.files.detail import FileDetailMixin
from workroom.files.streams import FileStreamMixin


class FileViewsMixin(FileDetailMixin, FileStreamMixin):
    pass
