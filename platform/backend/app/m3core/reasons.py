"""Turn check reasons into short, coloured, easy-to-scan text for the GUI."""
from __future__ import annotations
import re

# (category label, Streamlit colour, keywords) — first match wins.
CATEGORIES = [
    ('Resin-family chemistry', 'red', ('resin protocol', 'resin–sand combination', 'does not occur in the original data')),
    ('Target missed', 'orange', ('target check',)),
    ('Outside data boundary', 'violet', ('original-data boundary',)),
    ('Flag / source profile', 'blue', ('source profile', 'filled-in value')),
    ('Module 2 model failure', 'gray', ('module 2', 'did not converge', 'training')),
    ('Recipe structure', 'red', ('one-hot', 'organic', 'cooling-water', 'nonnegative', 'must be 0 or 1', 'stages', 'indicator')),
    ('Test standard', 'blue', ('mapping', 'standards entry', 'procedure criteria', 'prediction or required test')),
]
STYLE = {'red': 'background-color:#fee2e2;color:#991b1b;font-weight:600',
         'orange': 'background-color:#ffedd5;color:#9a3412;font-weight:600',
         'violet': 'background-color:#ede9fe;color:#5b21b6;font-weight:600',
         'blue': 'background-color:#dbeafe;color:#1e40af;font-weight:600',
         'gray': 'background-color:#f1f5f9;color:#334155;font-weight:600',
         'green': 'background-color:#dcfce7;color:#166534;font-weight:600'}


def category(reason: str) -> tuple[str, str]:
    text = str(reason).lower()
    for label, colour, keys in CATEGORIES:
        if any(k in text for k in keys):
            return label, colour
    return 'Other', 'gray'


def _bold(text: str) -> str:
    text = text.replace('*', '\\*')
    # parameter = value  ->  **parameter = value**
    text = re.sub(r'\b([a-z][a-z_]*_(?:pct|C|kg|s|of_resin|missing|stages)?[a-z_]*)\s*=\s*([-+]?[\d.]+(?:e-?\d+)?)',
                  r'**\1 = \2**', text)
    # numeric limits in brackets, e.g. [128.3, 191]
    text = re.sub(r'(\[[-\d.]+, [-\d.]+\])', r'**\1**', text)
    # predicted X vs requested Y = Z % off
    text = re.sub(r'predicted ([\d.]+) vs requested ([\d.]+)', r'predicted **\1** vs requested **\2**', text)
    text = re.sub(r'= ([\d.]+ ?%? off)', r'= **:red[\1]**', text)
    # "uses X % hexa" / "allowed ±X"
    text = re.sub(r'uses ([\d.]+(?: – [\d.]+)? %)', r'uses **\1**', text)
    text = re.sub(r'(allowed ±[\d.]+ ?%?)', r'**\1**', text)
    text = re.sub(r'(Flag combination Ca-Temperature-Process = [\d-]+)', r'**\1**', text)
    return text


def badge(reason: str) -> str:
    label, colour = category(reason)
    return f':{colour}-badge[{label}]'


def format_reason(reason: str) -> str:
    """Markdown: coloured category badge + reason with key values in bold."""
    text = re.sub(r'^[A-Z0-9_]+(?:_[A-Za-z0-9]+)*: ', '', str(reason).strip())  # drop leading recipe ID
    text = re.sub(r'^Target check: ', '', text)
    return f'{badge(reason)} {_bold(text)}'


def format_list(reasons) -> str:
    return '\n'.join(f'- {format_reason(r)}' for r in dict.fromkeys(reasons) if str(r).strip())


def main_categories(reasons) -> str:
    """Comma-separated category labels for a table cell."""
    labels = list(dict.fromkeys(category(r)[0] for r in reasons if str(r).strip()))
    return ', '.join(labels)


def category_style(value: str) -> str:
    first = str(value).split(',')[0].strip()
    for label, colour, _ in CATEGORIES:
        if first == label:
            return STYLE[colour]
    return STYLE['green'] if first in ('', 'None') else ''
