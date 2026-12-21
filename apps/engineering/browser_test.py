"""Run against the isolated demo only."""

from pathlib import Path
from playwright.sync_api import sync_playwright
import time
import os

base = "http://127.0.0.1:" + os.getenv("LL_DEMO_PORT", "8765")

out = Path("docs/engineering-base")
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport=dict(width=1440, height=900))
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda ex: errors.append(str(ex)))
    page.on(
        "response",
        lambda r: errors.append(str(r.status) + r.url) if r.status >= 400 else None,
    )
    page.goto(base)
    page.get_by_text("Считыватель", exact=True).first.wait_for()
    assert "DEMO" in page.locator("#server").inner_text()
    page.screenshot(path=out / "equipment.png")

    def click(label):
        page.get_by_role("button", name=label, exact=True).first.click()

    page.get_by_text("R-01", exact=True).first.click()
    page.locator("dialog").get_by_role("button", name="Связи", exact=True).click()
    page.get_by_text("Точка прохода", exact=True).first.wait_for()
    page.screenshot(path=out / "relations.png")
    click("Закрыть")
    page.get_by_role("row").filter(has_text="ACS-01").get_by_role("checkbox").check()
    click("Диапазон")
    page.locator("dialog select").select_option("name")
    page.locator("dialog textarea").fill("Тест диапазона")
    click("Проверить")
    click("Сохранить диапазон")
    page.get_by_text("Тест диапазона", exact=True).click()
    click("История")
    click("Восстановить v1")
    page.locator("dialog").wait_for(state="hidden")
    click("Главная")
    page.get_by_text("Последние изменения", exact=True).wait_for()
    click("Закрыть")
    page.get_by_text("R-01", exact=True).click()
    page.locator("dialog [name=comments]").fill("Local note")
    click("В локальные черновики")
    click("Главная")
    click("На этом компьютере")
    page.locator("dialog button").filter(has_text="Изделия · Считыватель").first.click()
    assert page.locator("dialog [name=comments]").input_value() == "Local note"
    click("Отмена")
    click("Новый комплект")
    prefix = "SET-" + str(time.time_ns())[-9:]
    for k, v in dict(
        prefix=prefix,
        product="Считыватель карт",
        newProject="Проект " + prefix,
        klass="Точка входа",
        role="Считыватель входа",
        group="Вход",
        designation="X",
        model="Fixture " + prefix,
        modelType="M",
        schematic="Fixture detail " + prefix,
        schematicType="N",
        tag="Fixture tag " + prefix,
        tagType="T",
        origin="Test source",
        destination="Test target",
    ).items():
        page.locator("dialog [name=" + k + "]").fill(v)
    page.locator("dialog [name=state]").select_option("approved")
    click("Проверить комплект")
    click("Сохранить комплект")
    page.get_by_text(prefix + "-item", exact=True).wait_for()
    click("Проекты")
    click("+ Создать")
    code = "UI-" + str(time.time_ns())
    page.locator("[name=code]").fill(code)
    page.locator("[name=name]").fill("Тест интерфейса")
    click("Сохранить")
    page.get_by_text(code, exact=True).click()
    click("В архив")
    page.locator("dialog").wait_for(state="hidden")
    click("Сопоставления")
    page.get_by_text("R-S", exact=True).wait_for()
    page.get_by_text("R-S", exact=True).click()
    click("Условия")
    editor = page.locator("dialog").last
    editor.get_by_placeholder("Поле", exact=True).fill("name")
    editor.get_by_placeholder("Значение", exact=True).fill("Demo")
    editor.get_by_role("button", name="Применить").click()
    assert "Demo" in page.locator('dialog [name="conditions"]').input_value()
    click("Отмена")
    click("Связи ↔")
    page.get_by_text("R-S →", exact=True).wait_for()
    page.screenshot(path=out / "mapping.png")
    click("Закрыть")
    click("Опубликовать")
    click("Подтвердить публикацию")
    page.locator("dialog").wait_for(state="hidden")
    click("Оборудование") if page.get_by_role(
        "button", name="Оборудование", exact=True
    ).count() else click("Изделия")
    # A separate client reads the release produced by this exact browser workflow.
    from tempfile import TemporaryDirectory
    import httpx
    from lowlife.engineering_revit import Context
    from lowlife.engineering_client import Cache
    from lowlife.settings_core import JsonStore

    with TemporaryDirectory() as temp:
        with httpx.Client(base_url=base, trust_env=False) as second:
            project = next(
                r["id"]
                for r in second.get(
                    "/api/v1/rows/projects", params={"q": prefix}
                ).json()["rows"]
                if r["code"] == prefix + "-project"
            )
            cache = Cache(
                base,
                project,
                lambda name, share: JsonStore(str(Path(temp) / name), share=share),
            )
            cache.sync(lambda url: second.get(url).raise_for_status().json())
        ctx = Context({"project": project}, cache.read(), "approved", "SKUD")
        (uid,) = ctx.identify(
            dict(category="OST_SecurityDevices", family="Fixture " + prefix, name="M")
        )
        result = ctx.decisions(uid, designation="X")
        rule = result["selected"]
        assert result["reason"] and rule["code"] == prefix + "-pair"
        assert ctx.rows[rule["node"]]["name"] == "N"
        assert ctx.documentation()[("X", "Fixture detail " + prefix, "N")] == [
            ("Fixture " + prefix, "M")
        ]
        (mapping,) = [
            r
            for r in ctx.catalog.by_kind["schematic_parameter_mappings"]
            if r["mapping"] == rule["id"]
        ]
        assert ctx.parameters(rule["id"], {mapping["origin"]: "A"}, "forward") == [
            (mapping["destination"], "A")
        ]
        assert any(
            r["code"] == prefix + "-mark"
            for r in ctx.catalog.by_kind["equipment_tag_mappings"]
        )
    click("Сопоставления")
    page.get_by_text(prefix + "-pair", exact=True).click()
    page.locator("dialog [name=priority]").fill("77")
    click("Сохранить")
    page.locator("dialog").wait_for(state="hidden")
    page.get_by_text(prefix + "-pair", exact=True).click()
    click("История")
    click("Восстановить v1")
    page.locator("dialog").wait_for(state="hidden")
    history = page.request.get(
        base + "/api/v1/history/equipment_schematic_mappings/" + rule["id"]
    ).json()
    assert [r["priority"] for r in history] == [10, 77, 10]
    click("Почему?")
    click("Построение")
    page.get_by_text("Подходящие правила", exact=True).wait_for()
    page.screenshot(path=out / "explanation.png")
    click("Закрыть")
    page.locator("#find").fill("solution_versions")
    page.locator("nav button").first.click()
    page.locator("#find").fill("")
    page.get_by_text("ACCESS-1", exact=True).first.click()
    click("Проверить комплектность")
    dialog = page.locator("dialog[open]").last
    product = dialog.locator("select").last
    product.locator("option").filter(has_text="R-01").first.wait_for(state="attached")
    product.select_option(label=product.locator("option").filter(has_text="R-01").first.text_content())
    click("Сверить состав")
    dialog.get_by_text("Недостаёт · 0", exact=True).wait_for()
    dialog.locator("input[type=number]").fill("2")
    click("Сверить состав")
    dialog.get_by_text("Вне состава · 1", exact=False).wait_for()
    click("Убрать")
    click("Сверить состав")
    dialog.get_by_text("Недостаёт · 1", exact=True).wait_for()
    click("Закрыть")
    click("EN")
    page.get_by_role("button", name="Home", exact=True).wait_for()
    page.get_by_role("button", name="equipment", exact=True).first.click()
    click("New set")
    page.get_by_text("Equipment · model → diagram", exact=True).wait_for()
    assert not errors, errors
    browser.close()
    print("Edge OK")
