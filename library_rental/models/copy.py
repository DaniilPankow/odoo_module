import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain


class LibraryCopy(models.Model):
    _name = "library.copy"
    _description = "Library Copy"
    _rec_name = "inventory_number"

    book_id = fields.Many2one("library.book", required=True, ondelete="restrict")
    inventory_number = fields.Char(
        string="Інвентарний номер",
        readonly=True,
        copy=False,
    )
    publish_year = fields.Char(string="Рік публікації примірника", size=4)
    is_available = fields.Boolean(
        compute="_compute_is_available",
        store=True,
    )
    condition = fields.Selection(
        [
            ("new", "Новий"),
            ("good", "Добрий"),
            ("damaged", "Пошкоджений"),
        ],
        default="good",
    )
    loan_ids = fields.One2many("library.loan", "copy_id")

    @api.depends("loan_ids.state")
    def _compute_is_available(self):
        for copy in self:
            copy.is_available = not any(
                loan.state == "active" for loan in copy.loan_ids
            )

    @api.constrains("publish_year")
    def _check_publish_year(self):
        for copy in self:
            if copy.publish_year and not re.fullmatch(r"\d{4}", copy.publish_year):
                raise ValidationError(
                    "Рік публікації примірника має містити рівно 4 цифри."
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("inventory_number") or vals.get("inventory_number") == "Новий":
                vals["inventory_number"] = self.env["ir.sequence"].next_by_code(
                    "library.copy"
                )
        return super().create(vals_list)

    @api.depends("inventory_number", "book_id.name")
    def _compute_display_name(self):
        for record in self:
            if not record.id or not record.inventory_number:
                record.display_name = "Новий примірник"
            elif record.book_id.name:
                record.display_name = f"{record.inventory_number}: {record.book_id.name}"
            else:
                record.display_name = record.inventory_number

    @api.model
    def _search_display_name(self, operator, value):
        if operator in Domain.NEGATIVE_OPERATORS:
            return NotImplemented
        return Domain.OR([
            Domain("inventory_number", operator, value),
            Domain("book_id.name", operator, value),
            Domain("book_id.author", operator, value),
        ])
