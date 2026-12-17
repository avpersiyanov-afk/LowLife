# -*- coding: utf-8 -*-
"""Read printable 2D strokes from Revit into memory for the sheet audit."""

from Autodesk.Revit.DB import (
    Category, CustomExporter, DisplayStyle, GraphicsStyle, GraphicsStyleType,
    IExportContext, IExportContext2D, IExportContextBase, LinePatternElement,
    RenderNodeAction, ScheduleSheetInstance, SectionType, Viewport,
)
from System import Guid

from lowlife.equipment_tags import id_int
from lowlife.room_explication_core import MM_IN_FOOT
from lowlife.sheet_graphics_core import Graphics, shape
from lowlife.slab_marks_core import polygon_bbox
from lowlife.tag_layout import rect_inflate, rect_intersection


_PAPER_EPSILON = 0.15 / MM_IN_FOOT
_PROCEED = RenderNodeAction.Proceed
_SOLID_PATTERN = LinePatternElement.GetSolidPatternId()


def _white(color):
    return color.IsValid and color.Red == color.Green == color.Blue == 255


class _ViewGraphics(IExportContext2D, IExportContextBase, IExportContext):
    # pythonnet needs the inherited interfaces listed explicitly. pyRevit
    # can reload Python modules while CLR callback types stay loaded.
    __namespace__ = "LowLife.DocumentationGraphics.Run" + Guid.NewGuid().ToString("N")

    def __init__(self, transform, regions):
        x, y, z, offset = transform.BasisX, transform.BasisY, transform.BasisZ, transform.Origin
        self.map_x = x.X, y.X, z.X, offset.X
        self.map_y = x.Y, y.Y, z.Y, offset.Y
        self.regions = regions
        self.shapes = []
        self.uncertain = set()
        self.seen_graphics = False

    def _point(self, point):
        ax, bx, cx, dx = self.map_x
        ay, by, cy, dy = self.map_y
        x, y, z = point.X, point.Y, point.Z
        return (ax * x + bx * y + cx * z + dx, ay * x + by * y + cy * z + dy)

    def _capture(self, vertices, properties, filled=False):
        self.seen_graphics = True
        points = tuple(self._point(point) for point in vertices)
        if len(points) < 2:
            return
        width = max(0.0, float(properties.LineWidth))
        bounds = rect_inflate(polygon_bbox(points), max(0.5 * width, _PAPER_EPSILON))
        if not any(rect_intersection(bounds, region) for region in self.regions):
            return
        if properties.Transparency >= 100:
            return
        color = properties.Color
        patterned = id_int(properties.PatternId) != -1 and properties.PatternId != _SOLID_PATTERN
        if not color.IsValid or _white(color) or patterned:
            self.uncertain.add(bounds)
        elif filled and len(points) >= 3:
            self.shapes.append(shape(points, filled=True))
        else:
            self.shapes.extend(shape((a, b), width) for a, b in zip(points, points[1:]) if a != b)

    def Start(self):
        return True

    def Finish(self):
        pass

    def IsCanceled(self):
        return False

    def OnViewBegin(self, node):
        return _PROCEED

    def OnViewEnd(self, element_id):
        pass

    def OnElementBegin(self, element_id):
        return _PROCEED

    def OnElementEnd(self, element_id):
        pass

    def OnElementBegin2D(self, node):
        return _PROCEED

    def OnElementEnd2D(self, node):
        pass

    def OnInstanceBegin(self, node):
        return _PROCEED

    def OnInstanceEnd(self, node):
        pass

    def OnLinkBegin(self, node):
        return _PROCEED

    def OnLinkEnd(self, node):
        pass

    def OnFaceBegin(self, node):
        return _PROCEED

    def OnFaceEnd(self, node):
        pass

    def OnFaceEdge2D(self, node):
        return _PROCEED

    def OnFaceSilhouette2D(self, node):
        return _PROCEED

    def OnCurve(self, node):
        return _PROCEED

    def OnPolyline(self, node):
        return _PROCEED

    def OnLineSegment(self, node):
        self._capture((node.StartPoint, node.EndPoint), node.LineProperties)

    def OnPolylineSegments(self, node):
        self._capture(node.GetVertices(), node.LineProperties, node.IsFilled)

    def OnText(self, node):
        if not (node.Text or u"").strip():
            return
        self.seen_graphics = True
        # TextNode provides a text box and style. Only line and filled-path
        # callbacks provide contours that can confirm a graphic collision.
        width = max(0.0, node.Width)
        height = max(0.0, node.Height)
        horizontal = {"Center": -0.5, "Right": -1.0}.get(str(node.HorizontalAlignment), 0.0)
        vertical = {"Middle": -0.5, "Top": -1.0}.get(str(node.VerticalAlignment), 0.0)
        a = node.Position + node.BaseDirection * (width * horizontal) + node.UpDirection * (height * vertical)
        b, c = node.BaseDirection * width, node.UpDirection * height
        bounds = rect_inflate(polygon_bbox([self._point(p) for p in (a, a + b, a + c, a + b + c)]),
                              _PAPER_EPSILON)
        if any(rect_intersection(bounds, region) for region in self.regions):
            self.uncertain.add(bounds)

    def OnRPC(self, node):
        self.uncertain.update(self.regions)

    def OnPolymesh(self, node):
        self.uncertain.update(self.regions)

    def OnLight(self, node):
        pass

    def OnMaterial(self, node):
        pass


def sheet_transform(viewport, view, drafting=False):
    if drafting:
        from Autodesk.Revit.DB import Transform, ViewType, XYZ
        if view.ViewType == ViewType.DraftingView and str(viewport.Rotation) == "None":
            outline = view.Outline
            center = viewport.GetBoxCenter()
            offset = XYZ(center.X - (outline.Min.U + outline.Max.U) / 2.0,
                         center.Y - (outline.Min.V + outline.Max.V) / 2.0, 0)
            return Transform.CreateTranslation(offset).ScaleBasis(1.0 / view.Scale)
    if not viewport.HasViewportTransforms() or not view.HasViewTransforms():
        return None
    mappings = view.GetModelToProjectionTransforms()
    if len(mappings) != 1:
        return None
    return viewport.GetProjectionToSheetTransform().Multiply(mappings[0].GetModelToProjectionTransform())


def _read_view(doc, viewport, view, regions, drafting=False):
    transform = sheet_transform(viewport, view, drafting) if view.DisplayStyle == DisplayStyle.HLR else None
    if transform is None:
        return Graphics((), tuple(regions))
    context = _ViewGraphics(transform, regions)
    exporter = CustomExporter(doc, context)
    try:
        exporter.IncludeGeometricObjects = True
        exporter.Export2DIncludingAnnotationObjects = True
        exporter.Export2DGeometricObjectsIncludingPatternLines = True
        exporter.ShouldStopOnError = True
        exporter.Export(view)
    finally:
        exporter.Dispose()
    if not context.seen_graphics:
        context.uncertain.update(regions)
    return Graphics(context.shapes, context.uncertain)


def _solid_border(doc, style_id, cached):
    if id_int(style_id) == -1:
        return False
    if style_id not in cached:
        try:
            graphics = doc.GetElement(style_id)
            category = (graphics.GraphicsStyleCategory if isinstance(graphics, GraphicsStyle)
                        else Category.GetCategory(doc, style_id))
        except Exception:
            category = None
        cached[style_id] = (category is not None and category.LineColor.IsValid
                            and not _white(category.LineColor)
                            and category.GetLinePatternId(GraphicsStyleType.Projection) == _SOLID_PATTERN)
    return cached[style_id]


def _body_grid(doc, body, x, y, rows, regions, cache):
    for row in rows:
        for column in range(body.FirstColumnNumber, body.LastColumnNumber + 1):
            span = body.GetMergedCell(row, column)
            if row != span.Top or column != span.Left or span.Bottom not in y or span.Right not in x:
                continue
            left, right = x[span.Left][0], x[span.Right][1]
            top, bottom = y[span.Top][0], y[span.Bottom][1]
            if not any(rect_intersection((left, bottom, right, top), region) for region in regions):
                continue
            style = body.GetTableCellStyle(row, column)
            for border, a, b in (
                    (style.BorderLeftLineStyle, (left, top), (left, bottom)),
                    (style.BorderRightLineStyle, (right, top), (right, bottom)),
                    (style.BorderTopLineStyle, (left, top), (right, top)),
                    (style.BorderBottomLineStyle, (left, bottom), (right, bottom))):
                if _solid_border(doc, border, cache):
                    yield shape((a, b))


def _schedule_graphics(doc, instance, schedule, box, regions):
    body = schedule.GetTableData().GetSectionData(SectionType.Body)
    cols = list(range(body.FirstColumnNumber, body.LastColumnNumber + 1))
    rows = list(range(body.FirstRowNumber, body.LastRowNumber + 1))
    if not body.NumberOfRows or not body.NumberOfColumns or not cols or not rows:
        return Graphics((), tuple(regions))
    left, top = float(instance.Point.X), float(instance.Point.Y)
    right = left
    x = {}
    for column in cols:
        width = float(body.GetColumnWidth(column))
        x[column] = (right, right + width)
        right += width
    padding = left - box[0]
    if (padding < -_PAPER_EPSILON or abs(padding - (box[2] - right)) > _PAPER_EPSILON
            or abs(top - box[3]) > _PAPER_EPSILON or right <= left):
        return Graphics((), tuple(regions))

    heights = schedule.GetScheduleHeightsOnSheet()
    body_top = top - float(heights.TitleHeight) - float(heights.ColumnHeaderHeight)
    bottom = box[1] + max(0.0, padding)
    footprint = (left, bottom, right, top)
    shapes = []
    cache = {}
    if schedule.Definition.ShowGridLines and body_top > bottom:
        if schedule.GetSegmentCount() <= 1:
            row_heights = list(heights.GetBodyRowHeights())
            if len(row_heights) == len(rows) and abs(body_top - sum(row_heights) - bottom) <= _PAPER_EPSILON:
                y = {}
                position = body_top
                for row, height in zip(rows, row_heights):
                    y[row] = (position, position - float(height))
                    position = y[row][1]
                shapes.extend(_body_grid(doc, body, x, y, rows, regions, cache))
        else:
            # A split segment has placement bounds but no reliable row indices.
            # A border shared by every row is valid for any segment's body.
            for column, coordinate, attr in ((cols[0], left, "BorderLeftLineStyle"),
                                             (cols[-1], right, "BorderRightLineStyle")):
                if all(_solid_border(doc, getattr(body.GetTableCellStyle(row, column), attr), cache)
                       for row in rows):
                    shapes.append(shape(((coordinate, body_top), (coordinate, bottom + _PAPER_EPSILON))))
    # Header, exact text contours and cell background are not represented by
    # the body grid. Use the actual table footprint for possible collisions.
    return Graphics(shapes, (footprint,) if bottom < top else tuple(regions))


def read_placement_graphics(doc, placement, regions, drafting=False):
    """Read the supported geometry of the placement and bound the omissions."""
    try:
        if isinstance(placement.element, Viewport):
            return _read_view(doc, placement.element, placement.view, regions, drafting)
        if isinstance(placement.element, ScheduleSheetInstance):
            return _schedule_graphics(doc, placement.element, placement.view, placement.boxes[0], regions)
    except Exception:
        # Revit can refuse graphical processing of specific views or tables.
        pass
    return Graphics((), tuple(regions))
