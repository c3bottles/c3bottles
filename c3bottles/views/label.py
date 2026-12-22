from base64 import b64encode
from io import BytesIO
from zipfile import ZipFile

import qrcode
from cairosvg import svg2pdf
from flask import Blueprint, Response, abort, render_template, request
from PyPDF2 import PdfReader, PdfWriter
from stringcase import lowercase, snakecase

from c3bottles import app
from c3bottles.model.category import Category
from c3bottles.model.drop_point import DropPoint
from c3bottles.views import needs_editing, needs_visiting

bp = Blueprint("label", __name__)


@bp.route("/label/<int:number>.pdf")
@needs_visiting
def for_dp(number: int):
    dp: DropPoint = DropPoint.query.get(number)
    if dp is None:
        return Response(_create_pdf(number, "Bottle Drop Point"), mimetype="application/pdf")
    return Response(_create_pdf(dp.number, dp.category.name), mimetype="application/pdf")


@bp.route("/label/<int:start>/<int:end>.pdf")
@needs_editing
def dp_range(start: int, end: int):
    output = PdfWriter()
    for number in range(start, end + 1):
        output.add_page(PdfReader(BytesIO(_create_pdf(number, "Bottle Drop Point"))).pages[0])
    f = BytesIO()
    output.write(f)
    return Response(f.getvalue(), mimetype="application/pdf")


@bp.route("/label/all.pdf")
@needs_visiting
def all_labels_pdf():
    output = PdfWriter()
    for dp in DropPoint.query.filter(DropPoint.removed == None).all():
        output.add_page(PdfReader(BytesIO(_create_pdf(dp.number, dp.category.name))).pages[0])
    f = BytesIO()
    output.write(f)
    return Response(f.getvalue(), mimetype="application/pdf")


@bp.route("/label/all.zip")
@needs_visiting
def all_labels_zip():
    f = BytesIO()
    with ZipFile(f, "w") as z:
        for dp in DropPoint.query.filter(DropPoint.removed == None).all():
            output = PdfWriter()
            output.add_page(PdfReader(BytesIO(_create_pdf(dp.number, dp.category.name))).pages[0])
            pdf = BytesIO()
            output.write(pdf)
            z.writestr(f"{dp.number}.pdf", pdf.getvalue())
    return Response(f.getvalue(), mimetype="application/x-zip")


@bp.route("/label/category/<int:number>.pdf")
@needs_visiting
def for_cat(number: int):
    cat = Category.get(number)
    if cat is None:
        return abort(404)
    output = PdfWriter()
    for dp in DropPoint.query.filter(
        DropPoint.category_id == cat.category_id, DropPoint.removed == None
    ).all():
        output.add_page(PdfReader(BytesIO(_create_pdf(dp.number, dp.category.name))).pages[0])
    f = BytesIO()
    output.write(f)
    return Response(f.getvalue(), mimetype="application/pdf")


def _create_pdf(number: int, categoryName: str):
    full_url = request.url_root + str(number)
    print(full_url)
    img = qrcode.make(full_url, border=1)
    f = BytesIO()
    img.save(f)
    b64 = b64encode(f.getvalue()).decode("utf-8")
    label_style = app.config.get("LABEL_STYLE", "default")
    specific_label_style = label_style + "_" + snakecase(lowercase(categoryName))
    try:
        return svg2pdf(
            render_template(f"label/{specific_label_style}.svg", number=number, qr=b64, full_url=full_url)
        )
    except:  # noqa
        return svg2pdf(
            render_template(f"label/{label_style}.svg", number=number, qr=b64, full_url=full_url)
        )
