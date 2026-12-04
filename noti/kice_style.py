"""평가원 발문 표현 조회(조각회의용). 「고쳐야 함」 판정은 내지 않고, 평가원이 이 표현을 언제·얼마나 썼는지와
같은 뜻의 평가원 표현을 보여 준다.

사용:
  python kice_style.py "다음 조건이 성립할 때"          # 표현 하나
  python kice_style.py --sentence "실수 a에 대하여 …"   # 원고 문장 하나(어절 3개씩 잘라 평가원에 없는 묶음을 찾음)
  python kice_style.py --json "…"                        # JSON 으로
말뭉치: 같은 폴더 corpus.jsonl, 없으면 공개 주소에서 받는다(표준 라이브러리만 씀).
수식은 $…$ 또는 □ 로 쓰면 □ 로 가려 비교한다. 조사가 붙은 꼴(「□의」)과 띄운 꼴은 같게 본다.
"""
import argparse, collections, json, re, sys, urllib.request
from pathlib import Path

URL = 'https://raw.githubusercontent.com/qod0615-cyber/ArchAI-assets/main/noti/corpus.jsonl'
RECENT = 3  # 최근 몇 개 학년도
# 뜻이 같은 평가원 발문 표현 묶음: (보일 이름, 찾을 꼴). 활용(만족시킬·만족시킨다·만족시키는)은 줄기로 묶는다.
SAME_MEANING = [
    [('조건을 만족시키-', r'조건을 만족시'), ('조건이 성립하-', r'조건이 성립'), ('조건을 만족하-', r'조건을 만족(?!시)')],
    [('~라 하자', r'라 하자'), ('~라 하면', r'라 하면'), ('~라 할 때', r'라 할 때')],
    [('~의 값을 구하시오', r'의 값을 구하시오'), ('~의 값은?', r'의 값은\?')],
    [('~에 대하여', r'에 대하여'), ('~에 관하여', r'에 관하여'), ('~에 대해', r'에 대해(?!여)')],
    [('최댓값', r'최댓값'), ('최대값', r'최대값')],
    [('최솟값', r'최솟값'), ('최소값', r'최소값')],
    [('실수 전체의 집합에서', r'실수 전체의 집합에서'), ('실수 전체의 집합으로', r'실수 전체의 집합으로'), ('실수 전체에서', r'실수 전체에서')],
    [('서로 다른', r'서로 다른'), ('각각 다른', r'각각 다른')],
]


def load(path=None):
    p = Path(path) if path else Path(__file__).with_name('corpus.jsonl')
    lines = p.read_text().splitlines() if p.exists() else urllib.request.urlopen(URL, timeout=60).read().decode().splitlines()
    meta = json.loads(lines[0])['_meta']
    return meta, [json.loads(x) for x in lines[1:]]


def norm(s):
    s = re.sub(r'\$[^$]*\$', '□', s)
    s = re.sub(r'□\s+(?=[가-힣])', '□', s)
    return re.sub(r'\s+', ' ', s).strip()


def label(r):
    exam = {'6': '6월', '9': '9월', '수능': '수능', '예시': '예시문항'}.get(r['exam'], r['exam'])
    form = f" {r['form']}" if r.get('form') else ''
    return f"{r['year']}학년도 {exam}{form} {r['no']}번"


def stats(phrase, rows, latest, pattern=None):
    key = norm(phrase)
    rx = re.compile(pattern) if pattern else None
    hit = [r for r in rows if (rx.search(norm(r['sentence'])) if rx else key in norm(r['sentence']))]
    qs = {}
    for r in hit:
        qs.setdefault(r['id'], r)
    years = collections.Counter(r['year'] for r in qs.values())
    recent_from = latest - RECENT + 1
    recent = sum(v for y, v in years.items() if y >= recent_from)
    before = sum(v for y, v in years.items() if y < recent_from)
    span = max(1, recent_from - min(years)) if years else 1
    if not years:
        trend = '평가원에 쓴 적 없음'
    elif min(years) >= latest - 1:
        trend = f'{min(years)}학년도에 처음 씀(최근 생긴 꼴)'
    elif recent == 0:
        trend = f'{max(years)}학년도 뒤로 안 씀(줄어듦)'
    elif recent / RECENT >= 1.5 * before / span:
        trend = '최근 늘어남'
    elif recent / RECENT <= 0.5 * before / span:
        trend = '최근 줄어듦'
    else:
        trend = '꾸준히 씀'
    latest_q = sorted(qs.values(), key=lambda r: (r['year'], r['exam'], r['no']), reverse=True)[:3]
    return {'표현': key, '문항 수': len(qs), '처음': min(years) if years else None, '마지막': max(years) if years else None,
            f'최근 {RECENT}개 학년도({recent_from}~{latest})': recent, '추세': trend,
            '학년도별': dict(sorted(years.items())), '최근 예': [f"{label(r)}: {r['sentence']}" for r in latest_q]}


def same_meaning(phrase, rows, latest):
    """조회한 표현에 든 꼴과 뜻이 같은 평가원 꼴들을 평가원 전체에서 센다(이 표현이 쓴 꼴에는 ← 표시)."""
    key = norm(phrase)
    out = []
    for group in SAME_MEANING:
        if any(re.search(rx, key) for _, rx in group):
            for name, rx in group:
                st = stats(name, rows, latest, rx)
                mine = ' ← 원고가 쓴 꼴' if re.search(rx, key) else ''
                out.append(f"{name}{mine}: {st['문항 수']}문항, {st['처음'] or '-'}~{st['마지막'] or '-'}학년도, 최근 {RECENT}년 {list(st.values())[4]}문항, {st['추세']}")
    return out


def report(phrase, rows, latest):
    return {'조회': stats(phrase, rows, latest), '같은 뜻의 평가원 표현': same_meaning(phrase, rows, latest)}


def sentence_check(sentence, rows, latest):
    """원고 문장을 어절 3개씩 잘라 평가원에 한 번도 없는 묶음만 조회한다."""
    words = norm(sentence).split(' ')
    corpus = ' \n '.join(norm(r['sentence']) for r in rows)
    out = []
    for i in range(len(words) - 2):
        g = ' '.join(words[i:i + 3])
        if re.search(r'[가-힣]{2}', g) and g not in corpus:
            out.append(report(g, rows, latest))
    return {'문장': sentence, '평가원에 없는 3어절 묶음': out}


def show(x, indent=0):
    pad = '  ' * indent
    if isinstance(x, dict):
        for k, v in x.items():
            if isinstance(v, (dict, list)) and v:
                print(f'{pad}{k}:'); show(v, indent + 1)
            else:
                print(f'{pad}{k}: {v}')
    elif isinstance(x, list):
        for v in x:
            if isinstance(v, (dict, list)):
                show(v, indent); print(pad + '-')
            else:
                print(f'{pad}- {v}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('text'); ap.add_argument('--sentence', action='store_true'); ap.add_argument('--json', action='store_true')
    ap.add_argument('--corpus')
    a = ap.parse_args()
    meta, rows = load(a.corpus)
    latest = max(r['year'] for r in rows if r['exam'] != '예시')
    res = sentence_check(a.text, rows, latest) if a.sentence else report(a.text, rows, latest)
    res = {'말뭉치': f"{meta['name']} {meta['version']}판({meta['questions']}문항)", **res}
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        show(res)


if __name__ == '__main__':
    main()
