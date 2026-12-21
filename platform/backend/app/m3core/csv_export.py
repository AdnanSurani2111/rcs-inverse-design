"""Complete, lossless-as-JSON CSV exports for all Module 3 candidates and revisions.

A wide master CSV contains every original recommendation column plus decision and
latest QC columns. A second audit ZIP contains normalized event/detail tables and
original inputs. Nested records are retained as JSON strings inside CSV columns.
"""
from __future__ import annotations
import csv
import io
import json
import zipfile
from .engine import as_python, number
from .recipe_review import recipe_value_review, recipe_attention


def cell(value):
    if value is None: return ''
    if isinstance(value,(list,tuple,dict)):
        value=json.dumps(as_python(value),ensure_ascii=False,sort_keys=True)
    if isinstance(value,bool): return 'True' if value else 'False'
    if isinstance(value,str) and value.startswith(('=','+','-','@','\t','\r')):
        return "'"+value  # prevent spreadsheet CSV formula injection
    return value


def csv_bytes(rows:list[dict], headers:list[str]|None=None)->bytes:
    rows=list(rows)
    headers=list(headers or [])
    if not headers:
        headers=list(dict.fromkeys(k for row in rows for k in row))
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=headers,extrasaction='ignore',lineterminator='\r\n')
    writer.writeheader()
    for row in rows: writer.writerow({k:cell(row.get(k)) for k in headers})
    return ('\ufeff'+stream.getvalue()).encode('utf-8')


def export_data(store, source_recommendations):
    """Return {name:bytes} for a full project snapshot, including unprocessed recipes."""
    source_rows=source_recommendations.to_dict(orient='records')
    input_headers=list(source_recommendations.columns)
    candidates={str(x.get('doe_id') or x.get('candidate_id') or x['recipe_id']):x for x in source_rows}
    current_ids=set(candidates)
    protocols=store.all_protocols()
    # Include already-saved candidates even when a different CSV is now loaded.
    # Their saved protocol retains the source recipe row (all its original fields).
    for info in protocols:
        cid=info['candidate_id']
        if cid not in candidates:
            saved=store.export(info['id'])['protocol']['candidate'].get('original_csv_row',{})
            candidates[cid]=dict(saved,candidate_id=cid)
            input_headers.extend(k for k in saved if k not in input_headers)
    by_candidate={}
    for info in protocols:
        by_candidate.setdefault(info['candidate_id'],[]).append(info)
    out={name:[] for name in (
        'candidate_latest','protocol_revisions','system_screenings','expert_reviews',
        'standards_mappings','weighing_lines','experiments','audit_events',
    )}

    def build_record(c_id, raw, bundle, revision):
        origin={f'input__{key}':as_python(raw.get(key)) for key in input_headers}
        origin['record_source']='CURRENT_SELECTED_CSV' if c_id in current_ids else 'PRIOR_SAVED_DATABASE'
        if bundle is None:
            return dict(origin,
                candidate_id=c_id,protocol_id='',protocol_revision='',protocol_status='NOT_GENERATED',
                source_approved_for_lab=raw.get('source_approved_for_lab',raw.get('approved_for_lab')),
                system_approved='',system_status='NOT_RUN',system_reason='',
                expert_approved='',expert_decision='PENDING',expert_reason='',
                approved_for_lab=False,ready_for_next_software_phase=False,
                rejection_or_hold_reasons='',standards_verified_count=0,experiment_count=0,
                latest_experiment_id='',latest_experiment_source='',latest_qc_status='',
                latest_bending_mean_MPa='',latest_loi_mean_pct='',latest_afs_fn='',
                full_record_json='')
        p=bundle['protocol']; status=bundle['approval']; exps=bundle['experiments']
        latest=exps[-1] if exps else {}; qc=latest.get('qc',{})
        mappings={s.get('property_key'):s for s in bundle['standards']}
        value_checks=recipe_value_review(p['candidate'],bundle['standards'])
        flags=p.get('screening',{}).get('hard_errors',[])
        reasons=list(flags)
        if status['expert_decision'] in ('REJECTED','REVISION_REQUIRED'):
            reasons.append(status['expert_reason'])
        reasons.extend(status.get('lab_blockers',[]))
        data=dict(origin,
            candidate_id=c_id,protocol_id=p.get('protocol_id'),
            protocol_revision=revision,protocol_status=p.get('status'),
            source_approved_for_lab=raw.get('source_approved_for_lab',raw.get('approved_for_lab')),
            system_approved=status['system_approved'],system_status=status['system_status'],
            system_reason=status['system_reason'],
            recipe_value_checks=value_checks,
            recipe_values_requiring_attention=' | '.join(r['Recipe-specific explanation'] for r in recipe_attention(value_checks)),
            system_explanations=status.get('system_explanations',[]),
            system_why_not_passed=' | '.join(r['Why it did not pass'] for r in status.get('system_explanations',[])),
            system_corrections_required=' | '.join(r['Correction required'] for r in status.get('system_explanations',[])),
            system_where_to_correct=' | '.join(dict.fromkeys(r['Where to correct'] for r in status.get('system_explanations',[]))),
            system_review_flags=status.get('system_review_flags',[]),
            expert_approved=status['expert_approved'],expert_decision=status['expert_decision'],
            expert_reason=status['expert_reason'],
            approved_for_lab=status['approved_for_lab'],
            ready_for_next_software_phase=status['ready_for_next_software_phase'],
            rejection_or_hold_reasons=list(dict.fromkeys(reasons)),
            standards_verified_count=sum(s.get('mapping_status')=='EXPERT_VERIFIED_DIRECT_METHOD'
                                        for s in bundle['standards']),
            experiment_count=len(exps),latest_experiment_id=latest.get('experiment_id',''),
            latest_experiment_source=latest.get('source_type',''),
            latest_qc_status=qc.get('qc_status',''),
            latest_bending_mean_MPa=qc.get('bending_mean_MPa'),
            latest_loi_mean_pct=qc.get('loi_mean_pct'),latest_afs_fn=qc.get('afs_fn'),
            batch_sand_kg=p.get('batch_sand_kg'),resin_family=p.get('material_families',{}).get('resin'),
            sand_family=p.get('material_families',{}).get('sand'),
            full_record_json=bundle)
        for key,entry in mappings.items():
            data[f'standard__{key}__designation']=entry.get('standard_id','')
            data[f'standard__{key}__body']=entry.get('standard_body','')
            data[f'standard__{key}__status']=entry.get('mapping_status','')
            data[f'standard__{key}__expert_verified']=entry.get('expert_verified',False)
            data[f'standard__{key}__software_status']=entry.get('software_mapping_status','')
            data[f'standard__{key}__confidence']=entry.get('software_confidence','')
            data[f'standard__{key}__conclusion']=entry.get('software_conclusion','')
            data[f'standard__{key}__evidence']=entry.get('evidence_url','')
        return data

    for cid,raw in candidates.items():
        versions=sorted(by_candidate.get(cid,[]),key=lambda x:x['revision'])
        if not versions:
            out['candidate_latest'].append(build_record(cid,raw,None,''))
            continue
        for version in versions:
            b=store.export(version['id']); p=b['protocol']; pid=version['id']
            rec=build_record(cid,raw,b,version['revision'])
            out['protocol_revisions'].append(rec)
            for line in p.get('weighing_table',[]):
                out['weighing_lines'].append({'candidate_id':cid,'protocol_id':pid,
                                             'revision':version['revision'],**line})
            for row in b['standards']:
                out['standards_mappings'].append({'candidate_id':cid,'protocol_id':pid,**row})
            for row in b['system_screenings']:
                out['system_screenings'].append({'candidate_id':cid,'protocol_id':pid,**row})
            for row in b['reviews']:
                out['expert_reviews'].append({'candidate_id':cid,'protocol_id':pid,**row})
            for row in b['experiments']:
                out['experiments'].append({'candidate_id':cid,'protocol_id':pid,**row})
            for row in b['audit_timeline']:
                out['audit_events'].append({'candidate_id':cid,'protocol_id':pid,**row})
        b=store.export(versions[-1]['id'])
        out['candidate_latest'].append(build_record(cid,raw,b,versions[-1]['revision']))
    result={
       '01_ALL_CANDIDATES_COMPLETE_RECORD.csv':csv_bytes(out['candidate_latest']),
       '02_ALL_PROTOCOL_REVISIONS_COMPLETE_RECORD.csv':csv_bytes(out['protocol_revisions']),
       '03_SYSTEM_APPROVAL_HISTORY.csv':csv_bytes(out['system_screenings']),
       '04_EXPERT_REVIEW_HISTORY.csv':csv_bytes(out['expert_reviews']),
       '05_KS_ISO_ASTM_MAPPINGS.csv':csv_bytes(out['standards_mappings']),
       '06_LAB_WEIGHING_LINES.csv':csv_bytes(out['weighing_lines']),
       '07_LAB_AND_DEMO_EXPERIMENTS.csv':csv_bytes(out['experiments']),
       '08_AUDIT_EVENTS.csv':csv_bytes(out['audit_events']),
       '09_ORIGINAL_RECOMMENDATIONS_UNMODIFIED_COLUMNS.csv':csv_bytes(source_rows,input_headers),
    }
    return result


def export_csv_zip(store, recommendations)->bytes:
    files=export_data(store,recommendations)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,data)
        z.writestr('README_EXPORT.txt',
            'Module 3 complete CSV export\n\n'
            '01: one row per candidate INCLUDING previously saved database candidates, original columns, current approvals and latest QC.\n'
            '02: one row per protocol revision, retaining complete nested bundle as JSON text.\n'
            '03-08: normalized system screening, expert review, standards, weighing, experiments and audit events.\n'
            '09: original imported recipe fields; no missingness flag is intentionally modified.\n\n'
            'system_approved=True means SOFTWARE handoff, not physical laboratory authorization.\n'
            'expert_approved blank means pending; False means rejected/revision.\n'
            'approved_for_lab=True requires both approvals and laboratory authorization gates.\n'
            'Predictions and demo measurements are not real experimental evidence.\n')
    return stream.getvalue()
