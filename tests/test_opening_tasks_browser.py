# -*- coding: utf-8 -*-
import copy
from lowlife import opening_tasks_browser as b


def rows():
    return [dict(status='new',discipline='ОВ',level='01',kind='wall',issue='1',attention=True,search_text='ОВ стена 500'),
            dict(status='accepted',discipline='ВК',level='02',kind='floor',issue='2',attention=False,search_text='ВК перекрытие 300'),
            dict(status='new',discipline='ОВ',level='02',kind='wall',issue='2',attention=True,search_text='ОВ стена 700')]


def test_filters_combine_without_mutating_cached_rows():
    data=rows();before=copy.deepcopy(data)
    assert b.select_rows(data,{'discipline':'ОВ','level':'02','kind':'wall','issue':'2','status':'new'})==[data[2]]
    assert data==before
    assert b.select_rows(data,{'discipline':'ВК','status':'new'})==[]


def test_attention_and_query_are_intersections_not_alternatives():
    data=rows()
    assert b.select_rows(data,query='700',attention=True)==[data[2]]
    assert b.select_rows(data,query='300',attention=True)==[]
    assert b.select_rows(data,query='стена ОВ',attention=True)==[data[0],data[2]]
    assert b.select_rows(data,query='cntyf')==[data[0],data[2]]


def test_empty_filters_restore_all_and_row_keys_distinguish_models():
    data=rows()
    assert b.select_rows(data)==data
    assert b.row_key({'source_model':'a'},'same')!=b.row_key({'source_model':'b'},'same')


def test_deleted_vis_boxes_are_opt_in_and_keep_their_issue_history():
    current=rows()[0]
    missing=dict(rows()[2],missing_box=True,record={'revision':2})
    data=[current,missing]
    before=copy.deepcopy(data)
    assert b.select_rows(data)==[current]
    assert b.select_rows([missing],attention=True)==[]
    assert b.select_rows(data,query='700',include_removed=True)==[missing]
    assert b.select_rows(data,include_removed=True)==data
    assert data==before


def test_search_position_numeric_id_and_issued_number_with_filters():
    row=dict(position='СС-П2.С.17',number='СС-ОТВ-00035',element_id='4379061',uid='uid-1',
             task_id='guid-1',level='Этаж П2',status='issued',revision=2)
    row['search_text']=b.search_text(row)
    for query in ('сс-п2.с.17','П2.С.17','С.17 П2','СС‑П2.С.17','CC-П2.C.17','4379061',
                  'СС-ОТВ-00035','uid-1','guid-1'):
        assert b.select_rows([row],query=query)==[row]
    assert not b.select_rows([row],query='П2.С.19')
    assert not b.select_rows([row],filters={'status':'draft'},query='4379061')
