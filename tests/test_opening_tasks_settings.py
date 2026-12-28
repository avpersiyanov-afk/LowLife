# -*- coding: utf-8 -*-
from lowlife import opening_tasks_settings as settings


def test_first_run_requires_project_names_instead_of_embedding_them(tmp_path,monkeypatch):
    monkeypatch.setenv('APPDATA',str(tmp_path))
    vis=settings.make('VIS')
    values=vis.load_saved_values()
    assert values['opening_project_param']==''
    assert values['opening_discipline']==''
    assert values['opening_json_param']==''
    assert 'opening_json_param' in [f.key for f in vis.fields if f.required]
    required={f.key for f in vis.fields if f.required}
    assert 'opening_status_param' in required
    assert not required.intersection({'opening_issue_param','opening_revision_param','opening_date_param'})
    assert values['size_extra_mm']==50.0
    assert values['opening_increase']=='none'
    assert 'max_slope_deg' not in {field.key for field in vis.fields}
    assert 'box_source_model' not in values  # target is explicitly selected per placement


def test_kr_settings_do_not_require_a_box_family_or_json_binding():
    kr=settings.make('KR')
    assert {f.key for f in kr.fields}=={'opening_project_param','opening_json_param','box_coord_mask'}
    assert {f.key for f in kr.fields if f.required}==set()


def test_ar_has_its_own_settings_store_and_only_receiver_fields(tmp_path,monkeypatch):
    monkeypatch.setenv('APPDATA',str(tmp_path))
    ar=settings.make('AR');kr=settings.make('KR')
    assert {f.key for f in ar.fields}=={'opening_project_param','opening_json_param'}
    assert ar.store.path()!=kr.store.path()
    assert ar.load_saved_values()['opening_project_param']==''


def test_project_code_is_independent_and_reads_only_configured_model_parameter(monkeypatch):
    import sys
    import lowlife
    from types import SimpleNamespace as NS
    calls=[]
    reader=NS(read_project_parameter=lambda doc,ref:calls.append(ref) or 'PROJECT')
    monkeypatch.setitem(sys.modules,'lowlife.params',reader)
    monkeypatch.setattr(lowlife,'params',reader,raising=False)
    doc=NS(ProjectInformation=NS(Number='MODEL-CODE'))
    assert settings.for_document({'opening_project':'STALE'},doc)['opening_project']=='MODEL-CODE'
    assert calls==[]
    assert settings.for_document({'opening_project_param':'Custom code'},doc)['opening_project']=='PROJECT'
    assert calls==['Custom code']
    assert settings.for_document({'opening_project_param':'Code [PROJECT_NUMBER]'},doc)['opening_project']=='PROJECT'
    assert calls[-1]=='Code [PROJECT_NUMBER]'


def test_installed_discipline_is_used_for_new_tasks(monkeypatch):
    from types import SimpleNamespace as NS
    from lowlife import opening_tasks_journal as journal
    monkeypatch.setattr(settings,'project_code',lambda doc,values:'P')
    monkeypatch.setattr(journal,'connection_value',lambda project,role,model:{'discipline':u'ОВиК'})
    doc=NS(ProjectInformation=NS(UniqueId='model'))
    assert settings.for_document({'opening_discipline':'OLD'},doc)['opening_discipline']==u'ОВиК'
    assert 'opening_discipline' not in settings.for_document({},doc)
    assert settings.make('VIS',doc).load_saved_values()['opening_discipline']==u'ОВиК'


def test_optional_host_filter_is_not_inherited_and_explicit_clear_is_preserved(tmp_path,monkeypatch):
    from lowlife.settings_core import JsonStore
    monkeypatch.setenv('APPDATA',str(tmp_path))
    JsonStore('LowLifeOther_settings.json').write({'box_host_filter_param':'Example classification'})
    form=settings.make('VIS')
    assert form.get_settings_silent()['box_host_filter_param']==''
    assert not next(f for f in form.fields if f.key=='box_host_filter_param').required
    form.save_values({'box_host_filter_param':'Explicit classification'})
    assert form.get_settings_silent()['box_host_filter_param']=='Explicit classification'
    form.save_values({'box_host_filter_param':''})
    assert form.get_settings_silent()['box_host_filter_param']==''


def test_explicit_level_pairs_are_local_to_one_model(tmp_path,monkeypatch):
    from types import SimpleNamespace as NS
    monkeypatch.setenv('APPDATA',str(tmp_path))
    a,b=[NS(ProjectInformation=NS(UniqueId=k,Number='P')) for k in ('a','b')]
    form=settings.make('VIS',a)
    key=next(f.key for f in form.fields if f.key.startswith('opening_level_pairs_'))
    form.save_values({key:'linked => local'})
    assert settings.for_document(form.get_settings_silent(),a)['opening_level_pairs']=='linked => local'
    assert not settings.for_document(settings.make('VIS',b).get_settings_silent(),b)['opening_level_pairs']
