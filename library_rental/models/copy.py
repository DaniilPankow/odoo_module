import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LibraryCopy(models.Model):
    _name = "library.copy"
    _description = "Library Copy"
    _rec_name = "inventory_number"

    book_id = fields.Many2one("library.book", required=True, ondelete="restrict")
    inventory_number = fields.Char(
        required=True,
        default=lambda self: self.env["ir.sequence"].next_by_code("library.copy"),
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
            if not vals.get("inventory_number"):
                vals["inventory_number"] = self.env["ir.sequence"].next_by_code(
                    "library.copy"
                )
        return super().create(vals_list)

    @api.depends("inventory_number", "book_id.name")
    def _compute_display_name(self):
        for record in self:
            if record.inventory_number and record.book_id.name:
                record.display_name = f"{record.inventory_number}: {record.book_id.name}"
            elif record.inventory_number:
                record.display_name = record.inventory_number
            else:
                record.display_name = "Новий примірник"
