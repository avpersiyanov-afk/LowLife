"use strict";
const $ = (s) => document.querySelector(s),
  box = $("article"),
  dialog = $("dialog"),
  grid = $("#grid"),
  tools = $("#tools"),
  pages = $("#pages");
const en = localStorage.lang === "en",
  tr = (a, b) => (en ? b : a);
const map = "equipment_schematic_mappings",
  param = "schematic_parameter_mappings";
let info,
  key = localStorage.table || "equipment",
  rows = [],
  offset = 0,
  sort = "code",
  desc = false,
  query = "",
  filters = {},
  picked = new Map(),
  cache = {},
  generation = 0;
const titles = {
  code: "Код",
  name: "Наименование",
  status: "Статус",
  version: "Версия",
  editor: "Редактор",
  author: "Автор",
  modified: "Изменено",
  source: "Источник",
  scope: "Область",
  description: "Описание",
  comments: "Комментарий",
  attributes: "Свойства",
  active: "Активно",
  role: "Роль",
  manufacturer: "Производитель",
  project: "Проект",
  system: "Система",
  node: "Узел схемы",
  model_type: "Тип модели",
  family: "Семейство",
  category: "Категория",
  priority: "Приоритет",
  conditions: "Условия",
  preferred: "Для построения",
  allowed: "Для проверки",
  purpose: "Назначение",
  group_id: "Группа",
  origin: "Откуда",
  destination: "Куда",
  direction: "Направление",
  operation: "Преобразование",
  product: "Изделие",
  symbol: "Типоразмер",
  designation: "Обозначение",
  model: "Модель",
  mapping: "Сопоставление",
  customer: "Заказчик",
  class_id: "Класс",
  tag: "Марка",
  created: "Создано",
  overrides: "Заменяет",
};
const statuses = {
  draft: "Черновик",
  proposed: "Предложено",
  review: "На проверке",
  approved: "Утверждено",
  rejected: "Отклонено",
  disabled: "Отключено",
  archived: "В архиве",
};
const name = (k) =>
  en
    ? k.replaceAll("_", " ")
    : info.tables[k]?.title || titles[k] || statuses[k] || k;
const el = (tag, text = "", cls = "") => {
  let e = document.createElement(tag);
  e.textContent = text;
  e.className = cls;
  return e;
};
const btn = (text, fn, cls = "") => {
  let e = el("button", text, cls);
  e.type = "button";
  e.onclick = fn;
  return e;
};
const field = (value = "", placeholder = "") => {
  let e = el("input");
  e.value = value;
  e.placeholder = placeholder;
  return e;
};
const list = (options, value) => {
  let e = el("select");
  for (let [k, v] of Object.entries(options)) e.add(new Option(v, k));
  e.value = value ?? "";
  return e;
};
const show = (text, ...nodes) => {
  box.replaceChildren(...nodes);
  $("#caption").textContent = text;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
};
const json = (x) => el("pre", JSON.stringify(x, null, 2));
function error(e) {
  let out = $("output");
  (dialog.open ? dialog : document.body).append(out);
  out.textContent = e.message || String(e);
  out.hidden = false;
  out.onclick = () => (out.hidden = true);
  setTimeout(out.onclick, 9000);
}
window.onunhandledrejection = (e) => error(e.reason);
async function api(path, body) {
  let binary = body instanceof Blob;
  let res = await fetch(
    "/api/v1/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "X-LowLife": "1",
            "Content-Type": binary
              ? "application/octet-stream"
              : "application/json",
          },
          body: binary ? body : JSON.stringify(body),
        },
  );
  if (!res.ok) {
    let msg = await res.text();
    try {
      msg = JSON.parse(msg).detail;
    } catch {}
    throw Error(
      (res.status === 409
        ? tr("Конфликт версий или ключей. ", "Version or key conflict. ")
        : "") + JSON.stringify(msg),
    );
  }
  return res.json();
}
const all = async (k) => {
  if (!cache[k])
    cache[k] = (async () => {
      let a = [],
        r;
      do {
        r = await api("rows/" + k + "?limit=500&offset=" + a.length);
        a.push(...r.rows);
      } while (a.length < r.total);
      return a;
    })();
  return cache[k];
};
const openRow = async (k, id) => edit(k, await api("record/" + k + "/" + id));
const groups = {
  [tr("Проекты", "Projects")]:
    "customers projects project_models project_profiles",
  [tr("Справочники", "Catalogs")]:
    "systems equipment_classes equipment_roles equipment revit_categories revit_families revit_family_types parameter_roles parameter_definitions cable_products routing_types",
  [tr("Сопоставления", "Mappings")]:
    "equipment_schematic_mappings schematic_parameter_mappings equipment_tag_mappings mapping_rules unidentified legacy_mappings",
  [tr("Проектирование", "Design")]:
    "solution_templates solution_versions solution_components equipment_connections assignments",
  [tr("Контроль качества", "Quality control")]:
    "requirements checks issues knowledge_articles",
  [tr("Администрирование", "Administration")]:
    "users roles permissions access_groups migration_inputs",
};
function navigation() {
  let nav = $("nav"),
    term = $("#find").value.toLowerCase(),
    used = new Set();
  nav.replaceChildren();
  if (!term)
    nav.append(
      el("small", tr("Обзор", "Overview")),
      btn(tr("Главная", "Home"), overview),
      btn(tr("Проверка правил", "Review rules"), conflicts),
    );
  for (let [group, names] of Object.entries({
    ...groups,
    [tr("Остальные таблицы", "Other tables")]: Object.keys(info.tables).join(
      " ",
    ),
  })) {
    let buttons = [];
    for (let k of names.split(" ")) {
      if (!info.tables[k] || used.has(k)) continue;
      used.add(k);
      if ((name(k) + " " + k).toLowerCase().includes(term))
        buttons.push(btn(name(k), () => select(k), k === key ? "current" : ""));
    }
    if (buttons.length) nav.append(el("small", group), ...buttons);
  }
}
function select(k) {
  key = localStorage.table = k;
  query = "";
  filters = {};
  sort = "code";
  desc = false;
  offset = 0;
  picked.clear();
  $("aside").classList.remove("open");
  navigation();
  draw();
}
const view = () => JSON.parse(localStorage["view-" + key] || "{}");
const saveView = (v) => (localStorage["view-" + key] = JSON.stringify(v));
function draw() {
  $("h1").textContent = name(key);
  $("#crumb").textContent =
    "LowLife   /   " +
    (Object.keys(groups).find((g) => groups[g].split(" ").includes(key)) ||
      tr("Данные", "Data")) +
    "   /   " +
    name(key);
  let search = field(query, tr("Поиск по таблице…", "Search…")),
    timer;
  search.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      query = search.value;
      offset = 0;
      load();
    }, 250);
  };
  tools.replaceChildren(
    search,
    btn(tr("Столбцы", "Columns"), columns),
    btn(tr("Фильтры", "Filters"), () => {
      saveView({ ...view(), filters: !view().filters });
      filters = {};
      load();
    }),
    btn(tr("Изменить", "Bulk"), bulk),
    btn(tr("Обмен", "Import/export"), exchange),
    el("i"),
  );
  if (["check_runs", "check_results"].includes(key)) {
    tools.replaceChildren(
      search,
      btn(tr("Столбцы", "Columns"), columns),
      btn(
        tr("Экспорт Excel", "Export Excel"),
        () => (location.href = "/api/v1/excel/" + key),
      ),
      btn(tr("Импорт запуска", "Import run"), runImport, "primary"),
    );
    load();
    return;
  }
  tools.append(btn(tr("Диапазон", "Range"), rangeEditor));
  if (key === "equipment")
    tools.append(btn(tr("Новый комплект", "New set"), wizard));
  if ([map, param].includes(key))
    tools.append(btn(tr("Связи ↔", "Links ↔"), visual));
  if (key === map) tools.append(btn(tr("Почему?", "Why?"), why));
  tools.append(btn(tr("+ Создать", "+ New"), () => edit(key, {}), "primary"));
  load();
}
function visible() {
  let fields = Object.keys(info.tables[key].fields);
  return (
    view().cols || [
      "code",
      "name",
      ...fields
        .filter(
          (k) =>
            ![
              "code",
              "name",
              "id",
              "description",
              "source",
              "comments",
              "scope",
              "attributes",
              "author",
              "created",
              "active",
              "status",
              "version",
              "editor",
              "modified",
            ].includes(k),
        )
        .slice(0, 4),
      "status",
      "version",
      "editor",
      "modified",
    ]
  );
}
function columns() {
  let v = view(),
    area = el("div", "", "fields"),
    checks = {},
    names = Object.keys(info.tables[key].fields);
  let group = list(
    {
      "": tr("Без группировки", "Ungrouped"),
      ...Object.fromEntries(names.map((k) => [k, name(k)])),
    },
    v.group,
  );
  for (let k of names) {
    let c = field();
    c.type = "checkbox";
    c.checked = visible().includes(k);
    checks[k] = c;
    let l = el("label", name(k));
    l.prepend(c);
    area.append(l);
  }
  show(
    tr("Столбцы и группировка", "Columns and grouping"),
    group,
    area,
    btn(
      tr("Применить", "Apply"),
      () => {
        let cols = names.filter((k) => checks[k].checked);
        if (cols.length) {
          saveView({ ...v, cols, group: group.value });
          sort = group.value || "code";
          dialog.close();
          load();
        }
      },
      "primary",
    ),
  );
}
async function load() {
  let token = ++generation,
    k = key,
    v = view(),
    fields = info.tables[k].fields,
    cols = visible();
  let r = await api(
    "rows/" +
      k +
      "?" +
      new URLSearchParams({
        q: query,
        offset,
        sort: v.group || sort,
        desc,
        filters: JSON.stringify(filters),
      }),
  );
  let refs = {};
  let requests = {};
  for (let c of cols)
    if (info.tables[fields[c].type]) {
      let t = fields[c].type;
      requests[t] = [
        ...new Set([
          ...(requests[t] || []),
          ...r.rows.map((x) => x[c]).filter(Boolean),
        ]),
      ];
    }
  if (Object.keys(requests).length) refs = await api("names", requests);
  if (token !== generation) return;
  rows = r.rows;
  let t = el("table"),
    h = t.createTHead().insertRow(),
    b = t.createTBody(),
    check = field();
  check.type = "checkbox";
  check.onchange = () => {
    rows.forEach((x) =>
      check.checked ? picked.set(x.id, x) : picked.delete(x.id),
    );
    load();
  };
  h.append(el("th"));
  h.firstChild.append(check);
  for (let c of cols) {
    let th = el(
      "th",
      name(c) + (sort === c ? (desc ? " ↓" : " ↑") : ""),
      c === cols[0] ? "pin" : "",
    );
    th.onclick = (e) => {
      if (e.target !== th || e.offsetX > th.clientWidth - 12) return;
      desc = sort === c && !desc;
      sort = c;
      load();
    };
    if (v.widths?.[c]) th.style.width = v.widths[c];
    th.onmouseup = () => {
      if (th.style.width)
        saveView({
          ...view(),
          widths: { ...view().widths, [c]: th.style.width },
        });
    };
    if (v.filters) {
      let f = field(filters[c] || "", "↵");
      f.onchange = () => {
        if (f.value) filters[c] = f.value;
        else delete filters[c];
        offset = 0;
        load();
      };
      th.append(f);
    }
    h.append(th);
  }
  let last = Symbol();
  for (let row of rows) {
    if (v.group && last !== row[v.group]) {
      last = row[v.group];
      let cell = b.insertRow().insertCell();
      cell.colSpan = cols.length + 1;
      cell.append(el("strong", last || "—"));
    }
    let tr = b.insertRow(),
      c = field();
    c.type = "checkbox";
    c.checked = picked.has(row.id);
    tr.classList.toggle("selected", c.checked);
    c.onchange = () => {
      c.checked ? picked.set(row.id, row) : picked.delete(row.id);
      tr.classList.toggle("selected", c.checked);
    };
    tr.insertCell().append(c);
    tr.onclick = (e) => {
      if (e.target !== c) edit(k, row);
    };
    for (let col of cols) {
      let td = tr.insertCell(),
        val = row[col],
        ref = fields[col].type;
      if (col === cols[0]) td.className = "pin";
      if (col === "status") td.append(el("span", name(val), "badge " + val));
      else if (refs[ref] && val) {
        let link = btn(refs[ref][val] || val, (e) => {
          e.stopPropagation();
          openRow(ref, val);
        });
        td.append(link);
      } else
        td.textContent =
          val == null
            ? "—"
            : typeof val === "object"
              ? JSON.stringify(val)
              : ["modified", "created"].includes(col)
                ? new Date(val).toLocaleString()
                : val;
      td.title = td.textContent;
    }
  }
  grid.replaceChildren(
    rows.length ? t : el("pre", tr("Нет записей", "No records")),
  );
  let prev = btn("‹", () => {
      offset -= 100;
      load();
    }),
    next = btn("›", () => {
      offset += 100;
      load();
    });
  prev.disabled = !offset;
  next.disabled = offset + 100 >= r.total;
  pages.replaceChildren(
    el("span", r.total + " " + tr("записей", "records")),
    el("i"),
    prev,
    el(
      "span",
      Math.floor(offset / 100) +
        1 +
        " / " +
        Math.max(1, Math.ceil(r.total / 100)),
    ),
    next,
  );
}
async function commit(items) {
  await api("changes?preview=true", items);
  let result = await api("changes", items);
  dialog.close();
  picked.clear();
  cache = {};
  await load();
  return result;
}
function bulk() {
  if (!picked.size) return error(tr("Выберите записи", "Select rows"));
  let option = list(
      Object.fromEntries(
        visible()
          .filter((c) => !info.tables[key].fields[c].readonly)
          .map((c) => [c, name(c)]),
      ),
      "status",
    ),
    value = field("archived");
  show(
    tr("Изменить · ", "Edit · ") + picked.size,
    option,
    value,
    btn(
      tr("Применить", "Apply"),
      async () => {
        let a = [...picked.values()];
        await commit(
          a.map((x) => ({
            entity: key,
            id: x.id,
            version: x.version,
            data: {
              [option.value]: parse(
                value.value,
                info.tables[key].fields[option.value].type,
              ),
            },
          })),
        );
      },
      "primary",
    ),
  );
}
function parse(v, t) {
  return v === ""
    ? null
    : ["int", "number", "bool", "json"].includes(t)
      ? JSON.parse(v)
      : v;
}
async function edit(k, row, draftId = null) {
  let form = el("form"),
    area = el("div", "", "fields"),
    tabs = el("div", "", "line"),
    inputs = {},
    meta = info.tables[k].fields;
  show(
    name(k) + "   /   " + (row.name || tr("Новая запись", "New record")),
    tabs,
    form,
  );
  if (["check_runs", "check_results"].includes(k)) {
    show(row.name, json(await api("runs/" + (row.run || row.id))));
    return;
  }
  if (row.id && k === "solution_versions")
    tabs.append(
      btn(tr("Проверить комплектность", "Check completeness"), () => auditKit(row)),
      btn(tr("Состав выпуска", "Published components"), async () =>
        show(
          row.name,
          json(await api("agent/expand_solution", { edition: row.id })),
        ),
      ),
    );
  if (row.id) {
    tabs.append(
      btn(tr("Связи", "Links"), () => links(k, row)),
      btn(tr("История", "History"), async () => {
        let hist = await api("history/" + k + "/" + row.id);
        show(
          tr("История · ", "History · ") + row.name,
          ...hist.flatMap((x) => [
            btn(tr("Восстановить v", "Restore v") + x.version, () =>
              commit([
                {
                  entity: k,
                  id: row.id,
                  version: row.version,
                  restore: x.version,
                },
              ]),
            ),
            json(x),
          ]),
        );
      }),
      btn(tr("Дублировать", "Duplicate"), () =>
        edit(k, { ...row, code: "", status: "draft", id: null }),
      ),
      btn(
        row.status === "archived"
          ? tr("Вернуть", "Restore")
          : tr("В архив", "Archive"),
        () =>
          commit([
            {
              entity: k,
              id: row.id,
              version: row.version,
              data: {
                status: row.status === "archived" ? "draft" : "archived",
              },
            },
          ]),
      ),
    );
    if (
      k === "unidentified" &&
      row.status !== "approved" &&
      info.role !== "editor"
    )
      tabs.append(
        btn(tr("Утвердить привязку", "Approve binding"), async () => {
          let symbol = inputs.symbol.value;
          if (!symbol)
            throw Error(tr("Выберите типоразмер", "Select a family type"));
          await api(
            "recognize/" +
              row.id +
              "?symbol=" +
              symbol +
              "&version=" +
              row.version,
            {},
          );
          dialog.close();
          cache = {};
          load();
        }),
      );
    tabs.append(el("small", row.id));
  }
  let fields = Object.entries(meta).filter(([, v]) => !v.readonly);
  await Promise.all(
    fields.map(async ([c, v]) => {
      let value =
        row[c] ??
        {
          status: "draft",
          active: true,
          scope: "corporate",
          source: "web",
          preferred: true,
          allowed: true,
        }[c] ??
        "";
      let opts =
        c === "status"
          ? Object.fromEntries(Object.keys(statuses).map((s) => [s, name(s)]))
          : v.type === "bool"
            ? { "": "—", true: tr("Да", "Yes"), false: tr("Нет", "No") }
            : null;
      if (c === "status" && info.role === "editor") {
        if (row.status === "approved") {
          opts = { review: name("review") };
          value = "review";
        } else
          for (let s of ["archived", "disabled", "approved"]) delete opts[s];
      }
      if (info.tables[v.type]) {
        let purpose =
          { model_type: "model", node: "schematic", tag: "tag" }[c] || "";
        let pick = await reference(v.type, value, purpose);
        pick.name = c;
        pick.required = v.required;
        inputs[c] = pick;
        return;
      }
      if (k === "checks" && c === "handler")
        opts = {
          "": "—",
          "sheet.parameter": tr(
            "Параметр листа или вида",
            "Sheet or view parameter",
          ),
          "revit.registry": tr("Реестр LowLife", "LowLife registry"),
        };
      if (c === "purpose" && k === "revit_families")
        opts = {
          model: tr("Модель", "Model"),
          schematic: tr("Схема", "Diagram"),
          tag: tr("Марка", "Tag"),
        };
      if (k === "solution_components" && c === "kind")
        opts = {
          required: tr("Обязательный", "Required"),
          optional: tr("Дополнительный", "Optional"),
          alternative: tr("Альтернативный", "Alternative"),
        };
      if (k === param && c === "operation")
        opts = {
          copy: tr("Копирование", "Copy"),
          join: tr("Объединение", "Join"),
          split: tr("Разбор", "Split"),
          template: tr("Шаблон", "Template"),
          sum: tr("Сумма", "Sum"),
          convert: tr("Единицы", "Units"),
          lookup: tr("Справочник", "Lookup"),
        };
      if (c === "direction") opts = { forward: "→", reverse: "←" };
      let input = opts ? list(opts, value) : field(value);
      if (
        v.type === "json" ||
        ["comments", "description", "body"].includes(c)
      ) {
        input = el("textarea");
        input.value = value
          ? typeof value === "object"
            ? JSON.stringify(value)
            : value
          : "";
      }
      input.name = c;
      input.required = v.required;
      input.oninput = () => input.classList.add("changed");
      inputs[c] = input;
    }),
  );
  for (let [c, v] of fields) {
    let l = el("label", name(c) + (v.required ? " *" : ""));
    if (inputs[c].searchBox) l.append(inputs[c].searchBox);
    l.append(inputs[c]);
    if (c === "conditions")
      l.append(
        btn(tr("Условия", "Conditions"), () => conditionEditor(inputs[c])),
      );
    area.append(l);
  }
  let ok = el("button", tr("Сохранить", "Save"), "primary");
  form.append(
    area,
    ok,
    btn(tr("В локальные черновики", "Save locally"), () => {
      const values = Object.fromEntries(
        fields.map(([c]) => [c, inputs[c].value]),
      );
      let id = draftId || draftPrefix() + crypto.randomUUID();
      localStorage.setItem(
        id,
        JSON.stringify({
          entity: k,
          base: row,
          values,
          time: new Date().toISOString(),
        }),
      );
      dialog.close();
    }),
    btn(tr("Отмена", "Cancel"), () => dialog.close()),
  );
  form.onsubmit = async (e) => {
    e.preventDefault();
    let data = {};
    for (let [c, v] of fields) {
      try {
        data[c] = parse(inputs[c].value, v.type);
      } catch {
        inputs[c].focus();
        throw Error(name(c) + " · JSON");
      }
    }
    ok.disabled = true;
    try {
      await commit([
        { entity: k, id: row.id, version: row.id ? row.version : 0, data },
      ]);
      if (draftId) localStorage.removeItem(draftId);
    } finally {
      ok.disabled = false;
    }
  };
}

async function links(k, row) {
  let flow = el("div", "", "flow"),
    tabs = el("div", "", "line");
  show(tr("Где используется · ", "Used by · ") + row.name, tabs, flow);
  let results = (await api("dependencies/" + k + "/" + row.id)).map((x) => [
    x.entity,
    x,
  ]);
  function paint(filter) {
    flow.replaceChildren();
    for (let [t, x] of results)
      if (!filter || filter === t)
        flow.append(
          btn(row.name, () => edit(k, row)),
          btn("→ " + name(t), () => {
            dialog.close();
            select(t);
          }),
          btn(x.name, () => openRow(t, x.id)),
        );
  }
  tabs.append(btn(tr("Все · ", "All · ") + results.length, () => paint()));
  for (let t of new Set(results.map((r) => r[0])))
    tabs.append(btn(name(t), () => paint(t)));
  paint();
}
async function visual() {
  let p = key === param,
    t = p ? "parameter_roles" : "revit_family_types";
  let [a, b] = await Promise.all([
    reference(t, "", p ? "" : "model"),
    reference(t, "", p ? "" : "schematic"),
  ]);
  let ids = [
    ...new Set(
      rows
        .flatMap((r) => [
          r[p ? "origin" : "model_type"],
          r[p ? "destination" : "node"],
        ])
        .filter(Boolean),
    ),
  ];
  let names = (await api("names", { [t]: ids }))[t];
  const options = el("div", "", "line");
  const system = await reference("systems", ""),
    project = await reference("projects", "");
  if (!p) {
    const l = el("label", name("system")),
      r = el("label", name("project"));
    l.append(system.searchBox, system);
    r.append(project.searchBox, project);
    options.append(l, r);
  }
  let label = (id) => names[id] || "—";
  let flow = el("div", "", "flow"),
    line = el("div", "", "flow");
  let leftBox = el(
      "label",
      p ? tr("Параметр модели", "Model parameter") : tr("Модель", "Model"),
    ),
    rightBox = el(
      "label",
      p ? tr("Параметр схемы", "Diagram parameter") : tr("Схема", "Diagram"),
    );
  leftBox.append(a.searchBox, a);
  rightBox.append(b.searchBox, b);
  line.append(
    leftBox,
    btn(
      tr("Связать →", "Link →"),
      () =>
        edit(
          key,
          p
            ? { origin: a.value, destination: b.value }
            : {
                model_type: a.value,
                node: b.value,
                system: system.value,
                project: project.value,
              },
        ),
      "primary",
    ),
    rightBox,
  );
  const paint = () => {
    flow.replaceChildren();
    for (let r of rows) {
      if (
        (system.value && system.value !== r.system) ||
        (project.value && project.value !== r.project)
      )
        continue;
      let left = r[p ? "origin" : "model_type"],
        right = r[p ? "destination" : "node"];
      flow.append(
        btn(label(left), () =>
          openRow(p ? "parameter_roles" : "revit_family_types", left),
        ),
        btn(
          (p ? r.operation : r.code) +
            (r.direction === "reverse" ? " ←" : " →"),
          () => edit(key, r),
        ),
        btn(label(right), () =>
          right
            ? openRow(p ? "parameter_roles" : "revit_family_types", right)
            : edit(key, r),
        ),
      );
    }
  };
  system.onchange = project.onchange = paint;
  paint();
  show(name(key), options, line, flow);
}
function why() {
  let area = el("textarea"),
    result = el("div"),
    r = [...picked.values()][0] || rows[0] || {};
  area.value = JSON.stringify(
    {
      system: r.system,
      model_type: r.model_type,
      designation: r.designation,
      role: r.role,
      project: r.project,
      customer: r.customer,
      model: r.model,
      purpose: r.purpose,
    },
    null,
    2,
  );
  let run = async (mode) => {
    let facts = JSON.parse(area.value);
    let decision = await api("resolve?mode=" + mode + "&entity=" + map, facts);
    let title = decision.ambiguous
      ? tr(
          "Конфликт. Уточните условия или приоритет",
          "Conflict. Refine conditions or priority",
        )
      : decision.matches.length
        ? tr("Подходящие правила", "Matching rules")
        : tr("Нет подходящих правил", "No matching rule");
    result.replaceChildren(el("strong", title));
    const cards = el("div", "", "cards");
    for (let rule of decision.matches) {
      let detail = btn(rule.code + " · " + rule.name, () => edit(map, rule));
      detail.append(
        el(
          "small",
          [rule.scope, rule.priority || 0, rule.source, name(rule.status)].join(
            " / ",
          ),
        ),
      );
      cards.append(detail);
    }
    result.append(cards, json(decision));
  };
  show(
    tr("Почему выбрано это соответствие?", "Why was this mapping selected?"),
    area,
    btn(tr("Построение", "Build"), () => run("build")),
    btn(tr("Проверка", "Check"), () => run("check")),
    result,
  );
}
async function exchange() {
  let file = field(),
    text = el("textarea"),
    area = el("div"),
    project = list(
      {
        "": tr("Проект", "Project"),
        ...Object.fromEntries(
          (await all("projects")).map((x) => [x.id, x.name]),
        ),
      },
      "",
    );
  text.placeholder = tr(
    "Вставьте строки Excel с заголовками полей",
    "Paste Excel rows with column headers",
  );
  file.type = "file";
  file.accept = ".xlsx,.csv,.json";
  let preview = async () => {
    let body = file.files[0] || new Blob([text.value]),
      fmt = file.files[0]?.name.split(".").pop() || "tsv";
    let path = "import/" + key + "?project=" + project.value + "&fmt=" + fmt,
      res = await api(path, body);
    area.replaceChildren(json(res.report));
    if (!res.report.some((x) => x[0] === "conflict"))
      area.append(
        btn(
          tr("Импортировать", "Import"),
          async () => {
            await api(path + "&apply=true&expected=" + res.token, body);
            cache = {};
            dialog.close();
            load();
          },
          "primary",
        ),
      );
  };
  show(
    tr("Обмен · ", "Exchange · ") + name(key),
    btn(
      tr("Экспорт Excel", "Export Excel"),
      () => (location.href = "/api/v1/excel/" + key),
    ),
    el("pre", Object.keys(info.tables[key].fields).join("\t")),
    project,
    file,
    text,
    btn(tr("Предпросмотр", "Preview"), preview),
    area,
  );
}
async function refresh() {
  info = await api("info");
  cache = {};
  $("#identity").textContent = info.actor + "  ·  " + info.role;
  $("#server").textContent =
    info.database +
    "  /  " +
    (info.demo ? "DEMO" : "LAN") +
    "   ·   v" +
    (info.releases[0]?.id || 0);
  $("#publish").hidden = info.role === "editor";
}
$("#versions").onclick = async () => {
  await refresh();
  let area = el("div");
  show(tr("Закреплённые версии", "Pinned versions"), area);
  if (info.role !== "editor") {
    for (let r of info.releases.slice(1)) {
      if (Object.values(info.pins).includes(r.id)) continue;
      let archived = info.archived.includes(r.id);
      area.append(
        btn(
          (archived
            ? tr("Вернуть v", "Restore v")
            : tr("Архивировать v", "Archive v")) + r.id,
          async () => {
            await api(
              "release_state?number=" + r.id + "&archive=" + !archived,
              {},
            );
            $("#versions").click();
          },
        ),
      );
    }
  }
  let options = Object.fromEntries(
    info.releases
      .filter((r) => !info.archived.includes(r.id))
      .map((r) => [
        r.id,
        "v" + r.id + " · " + new Date(r.created).toLocaleString(),
      ]),
  );
  for (let r of await all("projects")) {
    let line = el("div", "", "line"),
      current = info.pins[r.id],
      pick = list(options, current),
      report = el("div");
    line.append(
      el("strong", r.name),
      el("span", current ? "v" + current : tr("Нет публикации", "Unpublished")),
      pick,
      btn(tr("Сравнить", "Compare"), async () => {
        let d = await api(
            "compare?start=" + (current || 0) + "&end=" + pick.value,
          ),
          chosen = pick.value;
        report.replaceChildren(
          json(d),
          btn(
            tr("Перейти на v", "Switch to v") + chosen,
            async () => {
              await api(
                "pin?project=" +
                  r.id +
                  "&number=" +
                  chosen +
                  "&expected=" +
                  (current || 0),
                {},
              );
              dialog.close();
              refresh();
            },
            "primary",
          ),
        );
      }),
    );
    area.append(line, report);
  }
  if (info.role === "admin")
    area.append(
      btn(tr("Резервная копия", "Back up"), async () =>
        area.append(el("pre", await api("backup", {}))),
      ),
    );
};
$("#publish").onclick = async () => {
  let d = await api("compare");
  show(
    tr("Предпросмотр публикации", "Review publication"),
    el(
      "strong",
      tr("Добавлено ", "Added ") +
        d.added.length +
        tr("   ·   Изменено ", "   ·   Changed ") +
        d.changed.length +
        tr("   ·   Убрано ", "   ·   Removed ") +
        d.removed.length,
    ),
    json(d),
    btn(
      tr("Подтвердить публикацию", "Confirm publication"),
      async () => {
        await api("publish?expected=" + d.digest, {});
        await refresh();
        dialog.close();
        load();
      },
      "primary",
    ),
  );
};
$("#close").onclick = () => dialog.close();
$("#find").oninput = navigation;
$("#menu").onclick = () => $("aside").classList.toggle("open");
$("#theme").onclick = () =>
  (localStorage.dark = document.body.classList.toggle("dark"));
document.body.classList.toggle("dark", localStorage.dark === "true");
$("#language").onclick = () => {
  localStorage.lang = en ? "ru" : "en";
  location.reload();
};
if (en) {
  document.documentElement.lang = "en";
  document.title = "LowLife — Engineering database";
  $("#find").placeholder = "Find a section…";
  $("#theme").title = "Theme";
  $("aside header div").lastChild.textContent = "Engineering database";
  $("#language").textContent = "RU";
  $("#versions").textContent = "Versions";
  $("#publish").textContent = "Publish";
}
refresh().then(() => select(info.tables[key] ? key : "equipment"));

async function overview() {
  let data = await api("overview"),
    cards = el("div", "", "cards"),
    records = el("div", "", "cards");
  function paint(rows) {
    records.replaceChildren(
      ...rows.map((x) =>
        btn(
          name(x.entity) +
            " · " +
            x.name +
            " / " +
            name(x.status) +
            (x.version ? " · v" + x.version + " / " + x.editor : ""),
          () => openRow(x.entity, x.id),
        ),
      ),
    );
  }
  for (let [k, n] of Object.entries(data.counts))
    cards.append(
      btn(name(k) + " · " + n, () => {
        dialog.close();
        select(k);
      }),
    );
  show(
    tr("Обзор", "Overview"),
    cards,
    btn(tr("Последние изменения", "Recent activity"), () => paint(data.recent)),
    btn(tr("На этом компьютере", "Local drafts"), () => drafts(records)),
    btn(tr("Мои черновики", "My drafts"), () =>
      paint(data.drafts.filter((x) => x.status === "draft")),
    ),
    btn(tr("На согласовании", "Awaiting approval"), () =>
      paint(data.drafts.filter((x) => x.status !== "draft")),
    ),
    btn(tr("Аналитика", "Analytics"), () =>
      records.replaceChildren(
        json({
          [tr("Без проверок", "Without checks")]: data.unlinked,
          [tr("По проектам", "By project")]: data.projects,
          [tr("По системам", "By system")]: data.systems,
        }),
      ),
    ),
    records,
  );
  paint(data.recent);
}
async function conflicts() {
  let groups = await api("conflicts"),
    area = el("div", "", "cards");
  show(
    tr("Возможные конфликты · ", "Potential conflicts · ") + groups.length,
    el(
      "p",
      tr(
        "Одинаковый тип модели, система, уровень и приоритет. Проверьте пересечение условий.",
        "Same model type, system, scope and priority. Check for overlapping conditions.",
      ),
    ),
    area,
  );
  for (let group of groups) {
    let card = el("div");
    for (let x of group)
      card.append(btn(x.code + " · " + x.name, () => edit(map, x)));
    area.append(card);
  }
}
async function wizard() {
  let form = el("form"),
    area = el("div", "", "fields"),
    inputs = {},
    preview = el("div");
  function add(k, title, x) {
    let l = el("label", title);
    inputs[k] = x;
    x.required = true;
    x.name = k;
    l.append(x);
    area.append(l);
  }
  add("prefix", tr("Код комплекта", "Set code"), field());
  add("product", tr("Изделие", "Product"), field());
  let systems = await all("systems");
  add(
    "system",
    tr("Система", "System"),
    list(
      Object.fromEntries(systems.map((x) => [x.id, x.name])),
      systems.find((x) => x.code === "СКУД")?.id,
    ),
  );
  let projects = await all("projects");
  add(
    "project",
    tr("Проект", "Project"),
    list(
      {
        new: tr("Создать проект", "Create project"),
        ...Object.fromEntries(
          projects
            .filter((x) => x.status !== "archived")
            .map((x) => [x.id, x.name]),
        ),
      },
      "new",
    ),
  );
  add("newProject", tr("Новый проект", "New project"), field());
  inputs.project.onchange = () => {
    inputs.newProject.disabled = inputs.project.value !== "new";
  };
  add("klass", tr("Класс оборудования", "Equipment class"), field());
  add("role", tr("Функциональная роль", "Functional role"), field());
  add("group", tr("Категория в настройках схемы", "Diagram category"), field());
  add("designation", tr("Обозначение", "Designation"), field());
  let cats = await all("revit_categories");
  for (let [purpose, label, bic] of [
    ["model", tr("Модель", "Model"), "OST_SecurityDevices"],
    ["schematic", tr("Схема", "Diagram"), "OST_DetailComponents"],
    ["tag", tr("Марка", "Tag"), "OST_SecurityDeviceTags"],
  ]) {
    add(purpose + "Cat", label + " · BuiltInCategory", field(bic));
    add(purpose, label + tr(" · семейство", " · family"), field());
    add(purpose + "Type", label + tr(" · типоразмер", " · type"), field());
  }
  for (let k of ["origin", "destination"])
    add(
      k,
      k === "origin"
        ? tr("Параметр модели", "Model parameter")
        : tr("Параметр схемы", "Diagram parameter"),
      field(),
    );
  add(
    "state",
    tr("Состояние", "Status"),
    list(
      info.role === "editor"
        ? { review: tr("На проверке", "In review") }
        : {
            review: tr("На проверке", "In review"),
            approved: tr("Утверждено", "Approved"),
          },
      "review",
    ),
  );
  form.append(
    area,
    el("button", tr("Проверить комплект", "Validate set"), "primary"),
    preview,
  );
  form.oninput = () => preview.replaceChildren();
  form.onsubmit = async (e) => {
    e.preventDefault();
    let x = Object.fromEntries(
        Object.entries(inputs).map(([k, v]) => [k, v.value.trim()]),
      ),
      batch = [];
    function make(alias, entity, title, fields = {}) {
      batch.push({
        entity,
        alias,
        data: {
          code: x.prefix + "-" + alias,
          name: title,
          status: x.state,
          ...fields,
        },
      });
      return "@" + alias;
    }
    let project =
        x.project === "new"
          ? make("project", "projects", x.newProject)
          : x.project,
      system = x.system;
    let class_id = make("class", "equipment_classes", x.klass),
      role = make("role", "equipment_roles", x.role, { class_id });
    let product = make("item", "equipment", x.product, { role });
    make("system", "equipment_systems", x.product, { product, system });
    for (let purpose of ["model", "schematic", "tag"]) {
      let builtin = x[purpose + "Cat"],
        category =
          cats.find((c) => c.builtin === builtin)?.id ||
          make(purpose + "Cat", "revit_categories", builtin, { builtin });
      let family = make(purpose + "Family", "revit_families", x[purpose], {
        purpose,
        category,
        role,
      });
      make(purpose, "revit_family_types", x[purpose + "Type"], {
        family,
        role,
      });
    }
    make("representation", "product_types", x.product, {
      product,
      symbol: "@model",
    });
    let mapping = make("pair", map, x.product, {
      system,
      project,
      role,
      model_type: "@model",
      node: "@schematic",
      designation: x.designation,
      priority: 10,
      allowed: true,
      preferred: true,
      attributes: { category: x.group },
    });
    make("mark", "equipment_tag_mappings", x.product, { product, tag: "@tag" });
    for (let k of ["origin", "destination"]) {
      let r = make(k, "parameter_roles", x[k]),
        parameter = make(k + "Def", "parameter_definitions", x[k]);
      make(k + "Bind", "parameter_bindings", x[k], {
        role: r,
        parameter,
        project,
      });
    }
    make("copy", param, x.product, {
      mapping,
      origin: "@origin",
      destination: "@destination",
      direction: "forward",
      operation: "copy",
    });
    await api("changes?preview=true", batch);
    preview.replaceChildren(
      json(batch.map((x) => [name(x.entity), x.data.name, x.data.code])),
      btn(tr("Сохранить комплект", "Save set"), () => commit(batch), "primary"),
    );
  };
  show(
    tr("Оборудование · модель → схема", "Equipment · model → diagram"),
    form,
  );
}

async function auditKit(row) {
  const template = await api("record/solution_templates/" + row.solution);
  const project = await reference("projects", "");
  const entries = el("div"), result = el("div");
  let serial = 0;
  async function addItem() {
    const product = await reference("equipment", "");
    const line = el("div"), count = field("1");
    count.type = "number";
    count.min = "1";
    count.max = "10000";
    count.setAttribute("aria-label", tr("Количество", "Quantity"));
    line.append(product.searchBox, product, count, btn(tr("Убрать", "Remove"), () => {
      line.remove();
      invalidate();
    }));
    entries.append(line);
    invalidate();
  }
  function invalidate() {
    serial++;
    result.replaceChildren();
  }
  project.onchange = invalidate;
  project.searchBox.addEventListener("input", invalidate);
  entries.oninput = entries.onchange = invalidate;
  async function check() {
    invalidate();
    const token = serial, inventory = {};
    let n = 0;
    for (const line of entries.children) {
      const id = line.querySelector("select").value;
      const count = Number(line.querySelector("input[type=number]").value);
      if (!id || !Number.isInteger(count) || count < 1 || n + count > 10000)
        throw Error(tr("Выберите изделия и укажите от 1 до 10 000 единиц суммарно.",
                       "Select products and enter 1 to 10,000 units in total."));
      for (let i = 0; i < count; i++) inventory[++n] = id;
    }
    const report = await api("agent/audit_solution", {
      edition: row.id, project: project.value || null, system: template.system, inventory,
    });
    if (token !== serial) return;
    result.append(el("h3", tr("Недостаёт", "Missing") + " · " + report.missing));
    const table = el("table"), header = el("tr");
    for (const label of [tr("Редакция", "Revision"), tr("Позиция", "Component"),
        tr("Нужно", "Required"), tr("Найдено", "Found"), tr("Недостаёт", "Missing")])
      header.append(el("th", label));
    table.append(header);
    for (const p of report.parts) {
      const line = el("tr");
      for (const value of [p.path.join(" / "), p.name, p.optional ? tr("Доп.", "Optional") : p.quantity,
                            p.instances.length, p.missing]) line.append(el("td", String(value)));
      table.append(line);
    }
    result.append(table, el("p", tr("Вне состава", "Unused") + " · " + report.unused.length +
      tr(" · Не распознано", " · Unresolved") + " · " + report.unresolved.length));
  }
  show(row.name, el("p", tr("Последний опубликованный выпуск. Проект для условий применения",
    "Latest published release. Project for applicability conditions")), project.searchBox, project,
    entries, btn(tr("Добавить изделие", "Add product"), addItem),
    btn(tr("Сверить состав", "Compare inventory"), check, "primary"), result);
  await addItem();
}

async function reference(entity, value, purpose = "") {
  const select = list({ "": "—" }, ""),
    search = field("", tr("Поиск по коду или имени", "Find by code or name"));
  select.searchBox = search;
  let timer,
    epoch = 0;
  async function fill(q, selected) {
    const token = ++epoch;
    const result = await api(
      "rows/" +
        entity +
        "?" +
        new URLSearchParams({ q, limit: 60, lookup: true, purpose }),
    );
    if (token !== epoch) return;
    if (selected && !result.rows.some((x) => x.id === selected)) {
      const existing = await api("record/" + entity + "/" + selected);
      if (token !== epoch) return;
      result.rows.unshift(existing);
    }
    select.replaceChildren(
      new Option(
        result.total > 60
          ? "60 / " + result.total + tr(" · уточните поиск", " · refine search")
          : "—",
        "",
      ),
    );
    for (let x of result.rows)
      select.add(new Option(x.code + " · " + x.name, x.id));
    select.value = selected || "";
  }
  search.oninput = () => {
    clearTimeout(timer);
    epoch++;
    select.value = "";
    timer = setTimeout(() => fill(search.value, ""), 220);
  };
  await fill("", value);
  return select;
}
function conditionEditor(target) {
  const editor = el("dialog"),
    content = el("article"),
    tree = el("div"),
    op = list(
      {
        AND: tr("Все условия", "All conditions"),
        OR: tr("Любое условие", "Any condition"),
      },
      "AND",
    );
  const output = el("pre");
  function append() {
    const line = el("div", "", "line"),
      key = field("", tr("Поле", "Field")),
      method = list(
        {
          equals: tr("Равно", "Equals"),
          keyword: tr("Содержит", "Contains"),
          mask: tr("Маска", "Mask"),
          regex: tr("Шаблон", "Template"),
          typed: "JSON",
        },
        "equals",
      ),
      value = field("", tr("Значение", "Value")),
      negate = field();
    negate.type = "checkbox";
    negate.title = "NOT";
    line.append(
      negate,
      key,
      method,
      value,
      btn("×", () => line.remove()),
    );
    line.expr = () => {
      if (!key.value.trim() || !value.value)
        throw Error(tr("Заполните условие", "Complete this condition"));
      const v =
        method.value === "typed"
          ? JSON.parse(value.value)
          : method.value === "equals"
            ? value.value
            : { [method.value]: value.value };
      const term = { [key.value.trim()]: v };
      return negate.checked ? { NOT: term } : term;
    };
    tree.append(line);
  }
  function compose() {
    const terms = Array.from(tree.children, (x) => x.expr());
    let result = terms.length ? { [op.value]: terms } : {};
    if (target.value.trim() && terms.length)
      result = { AND: [JSON.parse(target.value), result] };
    return result;
  }
  append();
  content.append(
    el("strong", tr("Конструктор условий", "Condition editor")),
    el(
      "p",
      tr(
        "Флажок слева означает НЕ. Новые условия дополняют существующие через И. Для замены очистите поле JSON.",
        "Check the box to negate a condition. New conditions are joined with AND. Clear the JSON field to start over.",
      ),
    ),
    op,
    tree,
    btn(tr("+ Условие", "+ Condition"), append),
    btn(tr("Просмотр", "Preview"), () => {
      output.textContent = JSON.stringify(compose(), null, 2);
    }),
    btn(
      tr("Применить", "Apply"),
      () => {
        target.value = JSON.stringify(compose());
        target.dispatchEvent(new Event("input"));
        editor.close();
      },
      "primary",
    ),
    btn(tr("Отмена", "Cancel"), () => editor.close()),
    output,
  );
  content.onclick = (e) => {
    if (e.target.tagName === "BUTTON") e.stopPropagation();
  };
  editor.append(content);
  document.body.append(editor);
  editor.onclose = () => editor.remove();
  editor.showModal();
}
function runImport() {
  const file = field(),
    report = el("div");
  file.type = "file";
  file.accept = ".json";
  file.onchange = async () => {
    report.replaceChildren();
    const data = file.files[0];
    if (!data || data.size > 8388608)
      throw Error(tr("JSON до 8 МиБ", "JSON up to 8 MiB"));
    const body = JSON.parse(await data.text());
    report.append(
      json(body),
      btn(
        tr("Записать результаты", "Save results"),
        async () => {
          let result = await api("runs", body);
          show(tr("Запуск", "Run"), json(await api("runs/" + result.id)));
          load();
        },
        "primary",
      ),
    );
  };
  show(tr("Импорт запуска из Revit", "Import Revit run"), file, report);
}
function rangeEditor() {
  const selected = rows.filter((x) => picked.has(x.id));
  if (!selected.length || selected.length !== picked.size)
    throw Error(
      tr("Выберите строки одной страницы", "Select rows on a single page"),
    );
  const editable = visible().filter(
    (c) => !info.tables[key].fields[c].readonly,
  );
  if (!editable.length)
    throw Error(tr("Откройте редактируемые столбцы", "Show editable columns"));
  let start = list(
    Object.fromEntries(editable.map((c) => [c, name(c)])),
    editable[0],
  );
  let body = el("textarea"),
    preview = el("div");
  body.rows = 8;
  const columns = () => editable.slice(editable.indexOf(start.value));
  function reset() {
    body.value = selected
      .map((r) =>
        columns()
          .map((c) => {
            let v = r[c];
            if (v == null) return "";
            return typeof v === "object" ? JSON.stringify(v) : String(v);
          })
          .join("\t"),
      )
      .join("\n");
    preview.replaceChildren();
  }
  start.onchange = reset;
  body.oninput = () => preview.replaceChildren();
  reset();
  show(
    tr("Диапазон · ", "Range · ") + selected.length,
    el(
      "p",
      tr(
        "Строки в порядке таблицы. Вставьте диапазон Excel начиная с выбранного столбца. Ссылки задаются UUID.",
        "Use the table order. Paste Excel data from the selected column. Enter UUIDs for references.",
      ),
    ),
    start,
    body,
    btn(tr("Копировать", "Copy"), async () => {
      if (/(^|[\t\n])[=+\-@]/.test(body.value))
        throw Error(
          tr(
            "Используйте безопасный экспорт Excel для формул",
            "Use Excel export for formula-like cells",
          ),
        );
      await navigator.clipboard.writeText(body.value);
    }),
    btn(tr("Отменить правки", "Undo edits"), reset),
    btn(tr("Проверить", "Validate"), async () => {
      preview.replaceChildren();
      let lines = body.value.replace(/\r/g, "").split("\n");
      if (lines.length > selected.length && lines.at(-1) === "") lines.pop();
      if (lines.length > selected.length)
        throw Error(tr("Слишком много строк", "Too many rows"));
      let changes = [],
        diff = [];
      for (let [i, line] of lines.entries()) {
        let r = selected[i],
          data = {},
          cells = line.split("\t");
        if (cells.length > columns().length)
          throw Error(tr("Слишком много столбцов", "Too many columns"));
        for (let [j, val] of cells.entries()) {
          let c = columns()[j],
            v;
          try {
            v = parse(val, info.tables[key].fields[c].type);
          } catch {
            throw Error(r.code + " · " + name(c));
          }
          if (JSON.stringify(r[c]) !== JSON.stringify(v)) {
            data[c] = v;
            diff.push([r.code, name(c), r[c], v]);
          }
        }
        if (Object.keys(data).length)
          changes.push({ entity: key, id: r.id, version: r.version, data });
      }
      if (!changes.length) throw Error(tr("Нет изменений", "No changes"));
      await api("changes?preview=true", changes);
      preview.append(
        json(diff),
        btn(
          tr("Сохранить диапазон", "Save range"),
          () => commit(changes),
          "primary",
        ),
      );
    }),
    preview,
  );
}

function draftPrefix() {
  return "ll-draft/" + encodeURIComponent(info.actor) + "/";
}
function drafts(container) {
  container.replaceChildren();
  for (let id of Object.keys(localStorage).filter((k) =>
    k.startsWith(draftPrefix()),
  )) {
    const draft = JSON.parse(localStorage.getItem(id));
    const { entity, values, base } = draft;
    const cell = el("div");
    cell.append(
      btn(
        name(entity) + " · " + (values.name || values.code || "—"),
        async () => {
          const latest = base.id
            ? await api("record/" + entity + "/" + base.id)
            : base;
          let merged = { ...latest },
            conflicts = [];
          for (let [field, val] of Object.entries(values)) {
            const parsed = parse(val, info.tables[entity].fields[field].type);
            const old = JSON.stringify(base[field] ?? null),
              current = JSON.stringify(latest[field] ?? null),
              mine = JSON.stringify(parsed);
            if (old === mine) continue;
            if (old !== current && mine !== current)
              conflicts.push([field, parsed, latest[field]]);
            else merged[field] = parsed;
          }
          if (!conflicts.length) return edit(entity, merged, id);
          const area = el("div");
          let choices = [];
          for (let [k, left, right] of conflicts) {
            let s = list(
              {
                "": tr("Выберите значение", "Choose a value"),
                mine: tr("Мой вариант", "My version"),
                server: tr("Сервер", "Server"),
              },
              "",
            );
            choices.push([k, s, left, right]);
            area.append(
              el("strong", name(k)),
              json({ local: left, server: right }),
              s,
            );
          }
          show(
            tr("Параллельные изменения", "Concurrent changes"),
            area,
            btn(tr("Продолжить", "Continue"), () => {
              for (let [k, s, left, right] of choices) {
                if (!s.value) throw Error(tr("Выберите ", "Select ") + name(k));
                merged[k] = s.value === "mine" ? left : right;
              }
              edit(entity, merged, id);
            }),
          );
        },
      ),
      el("small", new Date(draft.time).toLocaleString()),
      btn(tr("Удалить локальную копию", "Delete local copy"), () => {
        localStorage.removeItem(id);
        cell.remove();
      }),
    );
    container.append(cell);
  }
  if (!container.children.length)
    container.append(el("small", tr("Черновиков пока нет", "No local drafts")));
}
