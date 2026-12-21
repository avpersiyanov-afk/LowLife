# -*- coding: utf-8 -*-
"""Dimensioned WPF cross-section, using the same coordinates as tray routing."""
from lowlife.i18n import tr
from lowlife import fire_boxes_core as core


def clear(canvas, editors):
    """Discard obsolete geometry without detaching the focused editor panel."""
    for child in list(canvas.Children):
        if child != editors.get('panel'):
            canvas.Children.Remove(child)


def draw(canvas, settings, section=None, editors=None):
    from System import Double
    from System.Windows import Size, Visibility
    from System.Windows.Controls import Canvas, TextBlock
    from System.Windows.Media import Brushes, RotateTransform
    from System.Windows.Shapes import Rectangle, Line

    section = section or core.mounting_section(settings)
    editors = editors or {}
    clear(canvas, editors)
    supported = section['mounting_supported']
    firebox = settings['product'] == 'FIREBOX'
    osk_mount = supported and not firebox
    for editor in editors.values():
        editor.Visibility = Visibility.Visible if osk_mount else Visibility.Collapsed
    gap = section['ceiling_gap'] if supported else 0
    bottom_mount = section.get('firebox_bottom_clearance', 0)
    # Reserve space for independent dimension chains below the enclosure and
    # include the external FIREBOX clearances in the visible physical extent.
    support_width = max(section['width'], section.get('crossbar_length', 0))
    scale = min(340.0/support_width,
                300.0/(section['height']+gap+bottom_mount+60))
    cx = 300.0
    cy = 100.0 + (section['height']/2+gap)*scale
    w, h = section['width'], section['height']
    cw, ch = section['cavity_width'], section['cavity_height']
    ix, iz = section['cavity_x'], section['cavity_z']
    configuration = section['wall_configuration']
    X = lambda value: cx + value*scale
    Y = lambda value: cy - value*scale

    def line_px(x1,y1,x2,y2,brush=Brushes.DimGray,thickness=1):
        item = Line()
        item.X1, item.Y1, item.X2, item.Y2 = x1,y1,x2,y2
        item.Stroke, item.StrokeThickness = brush,thickness
        canvas.Children.Add(item)

    def line(x1,z1,x2,z2,brush=Brushes.DimGray,thickness=1):
        line_px(X(x1),Y(z1),X(x2),Y(z2),brush,thickness)

    def rectangle(x,z,width,height,stroke,fill,thickness=1):
        item = Rectangle()
        item.Width, item.Height = width*scale,height*scale
        item.Stroke, item.Fill, item.StrokeThickness = stroke,fill,thickness
        Canvas.SetLeft(item,X(x-width/2))
        Canvas.SetTop(item,Y(z+height/2))
        canvas.Children.Add(item)

    def text(x,y,value,center=False,vertical=False,brush=Brushes.Black,size=14):
        item = TextBlock()
        item.Text, item.FontSize, item.Foreground = value,size,brush
        item.Background = Brushes.White
        item.Measure(Size(Double.PositiveInfinity,Double.PositiveInfinity))
        if vertical:
            item.LayoutTransform = RotateTransform(-90)
            x -= item.DesiredSize.Height
            y -= item.DesiredSize.Width/2
        elif center:
            x -= item.DesiredSize.Width/2
        # Keep extension lines from crossing the short FIREBOX dimension labels.
        if firebox:
            Canvas.SetZIndex(item,1)
        Canvas.SetLeft(item,x)
        Canvas.SetTop(item,y)
        canvas.Children.Add(item)

    def horizontal(x1,x2,y,label,extension_y=None,label_offset=4):
        if extension_y is not None:
            for x in (x1,x2):
                line_px(x,extension_y,x,y+5,Brushes.LightGray)
        line_px(x1,y,x2,y)
        for x in (x1,x2):
            line_px(x-4,y+4,x+4,y-4)
        text((x1+x2)/2,y+label_offset,label,center=True,size=13)

    def vertical(x,y1,y2,label,extension_x=None):
        if extension_x is not None:
            for y in (y1,y2):
                line_px(extension_x,y,x+4,y,Brushes.LightGray)
        line_px(x,y1,x,y2)
        for y in (y1,y2):
            line_px(x-4,y+4,x+4,y-4)
        text(x-4,(y1+y2)/2,label,vertical=True,size=13)

    fmt = lambda value: u'{:g}'.format(float(value))
    minimum = u'\u2265{:g}'
    text(25,15,u'{} EI {}  |  {}'.format(settings['product'], settings['rating'],
         tr(u'Поперечный разрез · размеры в мм',u'Cross-section \u00b7 dimensions in mm')),size=17)
    if section['wall'] is None:
        rectangle(0,0,w,h,Brushes.DarkOrange,Brushes.WhiteSmoke,2)
    elif configuration == 'closed':
        rectangle(0,0,w,h,Brushes.DarkOrange,Brushes.Bisque,2)
    else:
        wall = section['wall']
        top_wall = 0 if configuration == 'no_top' else wall
        left_wall = 0 if configuration == 'no_left' else wall
        right_wall = 0 if configuration == 'no_right' else wall
        rectangle(0,-h/2+wall/2,w,wall,Brushes.DarkOrange,Brushes.Bisque,2)
        if top_wall:
            rectangle(0,h/2-wall/2,w,wall,Brushes.DarkOrange,Brushes.Bisque,2)
        side_height = h-wall-top_wall
        if left_wall:
            rectangle(-w/2+wall/2,(wall-top_wall)/2,wall,side_height,Brushes.DarkOrange,Brushes.Bisque,2)
        if right_wall:
            rectangle(w/2-wall/2,(wall-top_wall)/2,wall,side_height,Brushes.DarkOrange,Brushes.Bisque,2)
        caption = {'no_top': tr(u'Без верхней стенки · к перекрытию',u'No top panel · against slab'),
                   'no_left': tr(u'Без левой стенки · к стене',u'No left panel · against wall'),
                   'no_right': tr(u'Без правой стенки · к стене',u'No right panel · against wall')}[configuration]
        text(25,45,caption)
        if configuration in ('no_left', 'no_right'):
            x = X(-w/2) if configuration == 'no_left' else X(w/2)
            outer_x = x-20 if configuration == 'no_left' else x+20
            y1,y2 = Y(h/2+gap)-20,Y(-h/2)+20
            line_px(x,y1,x,y2,Brushes.DimGray,2)
            line_px(outer_x,y1,outer_x,y2,Brushes.DimGray)
            for y in range(int(y1),int(y2)-20,12):
                line_px(x,y,outer_x,y+20,Brushes.LightGray)
    if section['wall'] is not None:
        rectangle(ix,iz,cw,ch,Brushes.Gray,Brushes.WhiteSmoke)

    if supported:
        # Slab thickness and anchor embedment are symbolic.
        slab_z = h/2+gap
        slab_y = Y(slab_z)
        line_px(X(-support_width/2)-25,slab_y,X(support_width/2)+25,slab_y,Brushes.DimGray,2)
        line_px(X(-support_width/2)-25,slab_y-20,X(support_width/2)+25,slab_y-20,Brushes.DimGray)
        for x in range(int(X(-support_width/2)-25),int(X(support_width/2)+25),12):
            line_px(x,slab_y,x+12,slab_y-20,Brushes.LightGray)
        text(cx,slab_y-42,tr(u'Перекрытие (условно)',u'Slab (symbolic)'),center=True)

        rod_bottom = -h/2-bottom_mount if firebox else iz-ch/2
        if osk_mount:
            profile = section['profile_height']
            if profile:
                rectangle(ix,iz-ch/2+profile/2,cw,profile,Brushes.Gray,Brushes.WhiteSmoke)
        rods = section['rods']
        length, depth = section['crossbar_length'], section['crossbar_height']
        end = ix+length/2
        for x in rods:
            line(x,rod_bottom,x,slab_z,Brushes.DimGray,2)
            line_px(X(x),slab_y-10,X(x),slab_y,Brushes.Black,4)
            if osk_mount:
                line_px(X(x)-4,slab_y,X(x)-4,Y(h/2),Brushes.LightPink,3)
                line_px(X(x)+4,slab_y,X(x)+4,Y(h/2),Brushes.LightPink,3)
        for z in section['crossbars']:
            rectangle(ix,z-depth/2,length,depth,Brushes.DimGray,Brushes.Gainsboro)

    if firebox:
        rectangle(0,0,cw,ch,Brushes.SteelBlue,Brushes.LightBlue)
        if cw*scale > 125 and ch*scale > 22:
            text(cx,cy-8,tr(u'Кабельные линии',u'Cable lines'),center=True)
        if supported:
            # A7-ФБ, sheets 3–5. The 60 mm dimension includes the profile.
            bar_bottom = Y(section['crossbars'][0]-depth)
            for x in rods:
                line_px(X(x)-4,bar_bottom,X(x)+4,bar_bottom,Brushes.Black,3)
            vertical(X(end)+40,slab_y,Y(h/2),fmt(gap),X(w/2))
            vertical(X(end)+32,Y(-h/2),bar_bottom,fmt(depth),X(end))
            vertical(X(end)+64,Y(-h/2),Y(rod_bottom),minimum.format(bottom_mount),X(rods[-1]))
            text(560,100,tr(u'Траверса 30×30',u'30\u00d730 crossbar'),size=15)
            text(560,126,tr(u'Длина траверсы ≥ {}',u'Crossbar length \u2265 {}').format(fmt(length)),size=13)
            text(560,148,tr(u'Шпильки М12, между осями ≥ {}',u'M12 rods, spacing \u2265 {}').format(fmt(rods[-1]-rods[0])),size=13)
            text(560,188,tr(u'Короб → ось шпильки ≥ {}',u'Box \u2192 rod axis \u2265 {}').format(fmt(rods[-1]-w/2)),size=13)
            text(560,210,tr(u'Ось → торец траверсы ≥ {}',u'Axis \u2192 crossbar end \u2265 {}').format(fmt(end-rods[-1])),size=13)
            text(560,232,tr(u'Зазор над крышкой H1 = {}',u'Lid clearance H1 = {}').format(fmt(gap)),size=13)
            text(560,272,tr(u'А7-ФБ, листы 3–5',u'A7-FB, sheets 3-5'),brush=Brushes.DimGray,size=13)
    else:
        if osk_mount:
            if gap:
                vertical(X(w/2)+25,Y(h/2+gap),Y(h/2),fmt(gap)+u' *')
            text(560,110,tr(u'Шпильки М8/М10 *',u'M8/M10 rods *'),size=13)
            if gap:
                text(560,132,tr(u'Розовое: огнезащита подвесов',u'Pink: rod fire protection'),size=12)
            text(560,155,tr(u'Траверсы 30×30',u'Crossbars 30×30'),size=13)
            text(560,177,tr(u'Стенка: {}',u'Wall: {}').format(fmt(section['wall'])),size=13)
            text(560,199,tr(u'В свету: {} × {}',u'Clear: {} × {}').format(fmt(cw),fmt(ch)),size=13)
            if profile:
                text(560,221,tr(u'Каркас днища: 50×40',u'Floor frame: 50×40'),size=13)
            if not editors:
                text(560,250,tr(u'Стенка → шпилька: {} *',u'Wall → rod: {} *').format(fmt(section['rod_inset'])),size=12)
                text(560,271,tr(u'Шпилька → лоток: {}',u'Rod → tray: {}').format(fmt(section['rod_to_tray'])),size=12)
        # OSK contains trays. FIREBOX has one undivided cable space.
        for row in section['trays']:
            left,right = row['x']-row['width']/2,row['x']+row['width']/2
            bottom,top = row['z']-row['height']/2,row['z']+row['height']/2
            line(left,top,left,bottom,Brushes.SteelBlue,3)
            line(left,bottom,right,bottom,Brushes.SteelBlue,3)
            line(right,bottom,right,top,Brushes.SteelBlue,3)
            text(X(row['x']),Y(row['z'])-8,str(row['index']+1),center=True)
            horizontal(X(left),X(right),Y(top)-14,fmt(row['width']))
            vertical(X(right)+13,Y(top),Y(bottom),fmt(row['height']))
        if settings['arrangement'] == 'vertical':
            ordered = sorted(section['trays'],key=lambda row: row['z'])
            for lower,upper in zip(ordered,ordered[1:]):
                top = lower['z']+lower['height']/2
                bottom = upper['z']-upper['height']/2
                vertical(X(-w/2)-16,Y(bottom),Y(top),fmt(bottom-top))
        else:
            ordered = sorted(section['trays'],key=lambda row: row['x'])
            for left,right in zip(ordered,ordered[1:]):
                a,b = left['x']+left['width']/2,right['x']-right['width']/2
                horizontal(X(a),X(b),Y(-h/2)+48,fmt(b-a),Y(section['tray_bottom']))
        # Physical clearances around the complete tray/cable group.
        if supported:
            for z, edge in ((section['tray_top'], 1), (section['tray_bottom'], -1)):
                right = max(r['x']+r['width']/2 for r in section['trays']
                            if abs(r['z']+edge*r['height']/2-z) < 0.001)
                line_px(X(right),Y(z),X(w/2)+44,Y(z),Brushes.LightGray)
            for z in (iz+ch/2, iz-ch/2):
                line_px(X(ix+cw/2),Y(z),X(w/2)+44,Y(z),Brushes.LightGray)
            vertical(X(w/2)+40,Y(iz+ch/2),Y(section['tray_top']),fmt(section['top_clear']))
            vertical(X(w/2)+40,Y(section['tray_bottom']),Y(iz-ch/2),fmt(section['bottom_clear']))
    if section['middle_rod_missing']:
        text(25,590,tr(u'Нужен проект дополнительной подвески: шпилька пересекает лотки.',
                        u'Extra suspension must be designed: a central rod intersects trays.'),brush=Brushes.Firebrick,size=13)

    floor_y = Y(-h/2-bottom_mount)
    dim_left = X(-support_width/2)
    inner_left, inner_right = ix-cw/2, ix+cw/2
    inner_bottom, inner_top = iz-ch/2, iz+ch/2
    tray_left = min(row['x']-row['width']/2 for row in section['trays'])
    tray_right = max(row['x']+row['width']/2 for row in section['trays'])
    # Width in the clear and both side panels share one dimension chain.
    if section['wall'] is not None:
        horizontal(X(inner_left),X(inner_right),floor_y+22,fmt(cw),floor_y)
        if configuration != 'no_left':
            horizontal(X(-w/2),X(inner_left),floor_y+22,fmt(section['wall']),floor_y)
        if configuration != 'no_right':
            horizontal(X(inner_right),X(w/2),floor_y+22,fmt(section['wall']),floor_y)
        if configuration != 'no_top':
            vertical(dim_left-24,Y(h/2),Y(inner_top),fmt(section['wall']),X(inner_left))
        vertical(dim_left-24,Y(inner_bottom),Y(-h/2),fmt(section['wall']),X(inner_left))
        vertical(dim_left-48,Y(inner_top),Y(inner_bottom),fmt(ch),X(inner_left))
    vertical(dim_left-74,Y(h/2),Y(-h/2),fmt(h),X(-w/2))
    if osk_mount:
        # Side clearances, including the two independent distances on each side
        # of an OSK group: inner wall -> rod axis -> tray envelope.
        left_rod, right_rod = section['rods'][0], section['rods'][-1]
        side_spans = [(inner_left,left_rod,-18),(left_rod,tray_left,4),
                      (tray_right,right_rod,4),(right_rod,inner_right,-18)]
        for start,stop,label_offset in side_spans:
            horizontal(X(start),X(stop),floor_y+72,fmt(stop-start),floor_y,label_offset)
        horizontal(X(tray_left),X(tray_right),floor_y+72,fmt(tray_right-tray_left),floor_y)
    horizontal(X(-w/2),X(w/2),floor_y+(68 if firebox else 100),fmt(w),floor_y)
    if firebox and supported:
        # Stagger the short spans so their minimum labels remain legible.
        for side,axis in ((-1,rods[0]),(1,rods[-1])):
            face, tip = side*w/2, side*end
            horizontal(X(face),X(axis),floor_y+68,minimum.format(abs(axis-face)),label_offset=-20)
            horizontal(X(axis),X(tip),floor_y+68,minimum.format(abs(tip-axis)))
        horizontal(X(rods[0]),X(rods[-1]),floor_y+110,minimum.format(rods[-1]-rods[0]),floor_y)
        horizontal(X(-end),X(end),floor_y+152,minimum.format(length),bar_bottom)
    if osk_mount:
        if len(rods) > 2:
            for a,b in zip(rods,rods[1:]):
                horizontal(X(a),X(b),floor_y+128,fmt(b-a),floor_y)
        horizontal(X(rods[0]),X(rods[-1]),floor_y+(156 if len(rods)>2 else 128),
                   tr(u'Между осями шпилек: {}',u'Rod axes: {}').format(fmt(rods[-1]-rods[0])),floor_y)
        for z in section['crossbars']:
            vertical(X(w/2)+64,Y(z),Y(z-depth),fmt(depth),X(end))
        profile = section['profile_height']
        if profile and section['floor_gap'] > 0.001:
            vertical(X(w/2)+86,Y(inner_bottom+profile),Y(inner_bottom),fmt(profile),X(inner_right))
        text(560,500,tr(u'Длина траверсы: {} мм',u'Crossbar length: {} mm').format(fmt(length)),size=12)
        text(560,522,tr(u'От днища до низа лотка: {} мм',u'Floor to tray bottom: {} mm').format(fmt(section['bottom_clear'])),size=12)
        gap_label = (tr(u'Над каркасом: {} мм',u'Above frame: {} mm') if profile else
                     tr(u'Под траверсой: {} мм',u'Below crossbar: {} mm'))
        text(560,544,gap_label.format(fmt(section['floor_gap'])),size=12)
        text(25,618,tr(u'* Проектные размеры. Шпильки и траверсы показаны на разрезе.',
                      u'* Project inputs. Rods and crossbars are shown in section.'),size=13)
