#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AIP の PDF から、Claude(claude.ai のプロジェクト・iPhone)が読むためのテキストを作って Google Drive の同期フォルダに置く
==========================================================================================================
入力: aip/1_AIP (PDF)/<日付>/(SWIM の AIP ファイルダウンロード。日付 = その版が有効になる日)
出力: <Drive>/マイドライブ/仕事/AIP_テキスト/<YYYY-MM-DD>/
        00_INDEX.md           … ファイルの一覧(AD2 は ICAO と和名)と使い方
        GEN_1.2.txt …         … GEN・ENR は節(GEN 1.2・ENR 3.1 …)ごと
        AD1.txt / AD2_RJTT.txt … / AD3_RJTI.txt / SUP.txt / AIC.txt
      <Drive>/マイドライブ/仕事/AIP_テキスト/README.md … どの版が今有効か
⚠ **ファイル名は英数字だけ**にする。日本語が入ったファイル名は Google Drive のコネクタで中身が空で返る(2026-12-07 に確認。
  GEN_2.4.txt は読めて AD2_RJTF_調布.txt・00_目次.md は空だった)。フォルダ名の日本語は問題ない
・ページの頭に「【GEN 1.2-3】」のようにページの柱を入れる(無ければ PDF のページ番号)
・同じ節・飛行場の有効日違いが並ぶので aip_pick で「その日に有効な版」を選ぶ(ENR_20261201 や RJOA__20261101 を読まない)
・日本語の文字の間に入る空白は詰める。表は -layout の桁のまま
・版は新しい方から --keep 個(既定 2)残し、古いものは消す(Drive のゴミ箱に入る)
⚠ 図・チャート(進入図・空域図)は文字しか残らない。正式なものは AIP 原本
⚠ SWIM のデータ。本人の Drive(非公開)に置くだけにして、共有・公開しない

使い方: python3 tools/aip_text.py [日付(例 20261126)] [--keep 2]   日付を省くと aip/ の最新
"""
import os, re, sys, glob, json, shutil, subprocess, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aip_pick import pick, part  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PDF = os.path.join(ROOT, 'aip', '1_AIP (PDF)')
DRIVE = glob.glob(os.path.expanduser('~/Library/CloudStorage/GoogleDrive-*/マイドライブ'))
J = r'[　-ヿ㐀-鿿＀-￯々〆〇ー・、。「」『』（）［］]'
PAGE_ID = re.compile(r'\b(GEN|ENR|AD)\s?(\d(?:\.\d{1,2})?)\s?[-–]\s?(\d{1,3})\b')


def norm(s):
    # 図の中の文字(地図のラベル)は CJK の面に化ける: U+4883〜U+4901 は ord−0x4882 がそのまま ASCII(䢳=1・䣔=R)
    s = re.sub(r'[䢃-䤁]', lambda m: chr(ord(m.group(0)) - 0x4882), s).replace('䤑', '°')
    s = s.replace('　', ' ')
    for _ in range(3):
        s = re.sub(r'(%s) (?=%s)' % (J, J), r'\1', s)
    s = '\n'.join(l.rstrip() for l in s.split('\n'))
    return re.sub(r'\n{3,}', '\n\n', s).strip()


def pages(pdf):
    return subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True).stdout.split('\f')


def page_id(t):
    """ページの柱(最初か最後の数行にある "ENR 3.1-5")"""
    ls = [l for l in t.split('\n') if l.strip()]
    for l in ls[:4] + ls[-4:]:
        m = PAGE_ID.search(l)
        if m: return m
    return None


def by_section(pdf, kind):
    """GEN/ENR を節ごとに分ける: {'ENR 3.1': [(柱, 本文)…]}"""
    out, cur = {}, kind + ' 0'
    for i, t in enumerate(pages(pdf)):
        if not t.strip(): continue
        m = page_id(t)
        if m and m.group(1) == kind:
            sec = m.group(2) if '.' in m.group(2) or kind == 'GEN' else m.group(2)
            cur = '%s %s' % (kind, sec)
            tag = '%s %s-%s' % (kind, m.group(2), m.group(3))
        else:
            tag = 'p.%d' % (i + 1)
        out.setdefault(cur, []).append((tag, norm(t)))
    return out


def whole(pdf):
    res = []
    for i, t in enumerate(pages(pdf)):
        if not t.strip(): continue
        m = page_id(t)
        res.append(('%s %s-%s' % m.groups() if m else 'p.%d' % (i + 1), norm(t)))
    return res


def write(path, title, eff, pgs, src):
    head = ('# %s\nAIP Japan %s 発効版(SWIM AIP ファイルダウンロード %s)から PDF の文字を抜いたもの。'
            '図・チャートは無い。表は桁ずれ・OCR ではないが改行の乱れがある。正式なものは AIP 原本で確認。\n\n' % (title, eff, src))
    with open(path, 'w') as f:
        f.write(head + '\n\n'.join('【%s】\n%s' % (tag, t) for tag, t in pgs) + '\n')


def main():
    if not DRIVE: sys.exit('Google Drive の同期フォルダ(マイドライブ)が見つからない')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    keep = int(sys.argv[sys.argv.index('--keep') + 1]) if '--keep' in sys.argv else 2
    iss = args[0] if args and args[0].isdigit() else sorted(d for d in os.listdir(PDF) if d.isdigit())[-1]
    eff = '%s-%s-%s' % (iss[:4], iss[4:6], iss[6:])
    base = os.path.join(DRIVE[0], '仕事', 'AIP_テキスト')
    dst = os.path.join(base, eff)
    tmp = dst + '.作成中'
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    D = os.path.join(PDF, iss)
    names = {}
    try:
        for a in json.load(open(os.path.join(ROOT, 'ad.json')))['f']:
            names[a['icao']] = a.get('n') or ''
    except Exception:
        pass
    files = []
    for kind in ('GEN', 'ENR'):
        f = part(glob.glob(os.path.join(D, kind + '_*.pdf')))
        if not f: continue
        for sec, pgs in sorted(by_section(f, kind).items(), key=lambda kv: [float(x) if x.replace('.', '').isdigit() else 0 for x in kv[0].split()[1].split('.')]):
            fn = '%s_%s.txt' % (kind, sec.split()[1]); write(os.path.join(tmp, fn), sec, eff, pgs, os.path.basename(f)); files.append((fn, sec, len(pgs)))
    f = part(glob.glob(os.path.join(D, 'AD1_*.pdf')))
    if f: write(os.path.join(tmp, 'AD1.txt'), 'AD 1 飛行場・ヘリポート 総論', eff, whole(f), os.path.basename(f)); files.append(('AD1.txt', 'AD 1', 0))
    for sub, label in (('AD2_Combine', 'AD2'), ('AD3', 'AD3')):
        for f in pick(glob.glob(os.path.join(D, sub, '*.pdf'))):
            icao = os.path.basename(f).split('_')[0]
            fn = '%s_%s.txt' % (label, icao)
            pgs = whole(f); write(os.path.join(tmp, fn), '%s %s %s' % (label, icao, names.get(icao, '')), eff, pgs, os.path.basename(f)); files.append((fn, '%s %s %s' % (label, icao, names.get(icao, '')), len(pgs)))
    for kind, title in (('SUP', 'AIP SUP(補足版)'), ('AIC', 'AIC(航空情報サーキュラー)')):
        f = part(glob.glob(os.path.join(D, kind + '_*.pdf')))
        if f: write(os.path.join(tmp, kind + '.txt'), title, eff, whole(f), os.path.basename(f)); files.append((kind + '.txt', title, 0))
    with open(os.path.join(tmp, '00_INDEX.md'), 'w') as w:
        w.write('# AIP Japan %s 発効版 テキスト(%d ファイル)\n\n' % (eff, len(files)))
        w.write('次の版の発効日の前日まで有効。GEN・ENR は節ごと、AD2 は飛行場ごと(ICAO と和名)。ページの頭の【ENR 3.1-5】は AIP のページ\n\n')
        w.write('| ファイル | 内容 | ページ |\n|---|---|---|\n' + ''.join('| %s | %s | %s |\n' % (a, b, c or '') for a, b, c in files))
    shutil.rmtree(dst, ignore_errors=True); os.replace(tmp, dst)
    vers = sorted((d for d in os.listdir(base) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', d)), reverse=True)
    for old in vers[keep:]:
        shutil.rmtree(os.path.join(base, old)); print('古い版を消した', old)
    vers = vers[:keep]
    today = datetime.date.today().isoformat()
    cur = next((v for v in vers if v <= today), vers[-1])
    with open(os.path.join(base, 'README.md'), 'w') as w:
        w.write('# AIP_テキスト の使い方\n\n'
                '- フォルダ名は AIP の**発効日**。**発効日が今日以前で一番新しいフォルダ**が今有効な版(それより新しいものは次の版の先行分)\n'
                '- 各フォルダの 00_INDEX.md にファイルの一覧。GEN・ENR は節ごと、AD2 は飛行場ごと(AD2_RJTT.txt。ICAO と和名の対応は 00_INDEX.md)\n'
                '- 図・チャートは入っていない。正式なものは AIP 原本・NOTAM・SUP で確認する\n\n'
                '置いてある版: %s(このファイルを作った %s 時点で有効なのは %s)\n' % (', '.join(vers), today, cur))
    sz = sum(os.path.getsize(os.path.join(dst, x)) for x in os.listdir(dst))
    print('→ %s  %d ファイル %.1f MB' % (dst, len(files) + 1, sz / 1e6))


if __name__ == '__main__':
    main()
