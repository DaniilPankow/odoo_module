import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LibraryBook(models.Model):
    _name = "library.book"
    _description = "Library Book"

    name = fields.Char(required=True)
    author = fields.Char()
    isbn = fields.Char()
    publish_year = fields.Char(string="Рік видання", size=4)
    cover_image = fields.Image("Обкладинка", max_width=512, max_height=512)
    copy_ids = fields.One2many("library.copy", "book_id")

    @api.constrains("publish_year")
    def _check_publish_year(self):
        for book in self:
            if book.publish_year and not re.fullmatch(r"\d{4}", book.publish_year):
                raise ValidationError("Рік видання має містити рівно 4 цифри.")
