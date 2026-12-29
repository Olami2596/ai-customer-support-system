"""Editorial visual system for the NexaFlow administration dashboard."""

CUSTOM_CSS = """
<style>

@import url(
    'https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap'
);

:root {
    --paper: #F5F3ED;
    --ink: #182B2B;
    --muted: #687674;
    --teal: #438D83;
    --teal-dark: #28685F;
    --amber: #C58B3A;
    --line: #E3E0D7;
    --white: #FFFEFB;
}

html,
body,
[class*="css"] {
    font-family: 'DM Sans', sans-serif;
    color: var(--ink);
}

.stApp {
    background: var(--paper);
}

[data-testid="stHeader"] {
    background: rgba(245, 243, 237, .92);
}

[data-testid="stSidebar"] {
    background: #ECEAE2;
    border-right: 1px solid var(--line);
}

[data-testid="stSidebar"] > div {
    padding-top: 1.5rem;
}

.block-container {
    max-width: 1440px;
    padding-top: 2.2rem;
    padding-bottom: 3rem;
}

h1,
h2,
h3 {
    font-family: 'Manrope', sans-serif !important;
    color: var(--ink) !important;
    letter-spacing: -.035em;
}

h1 {
    font-size: 2.15rem !important;
    font-weight: 800 !important;
}

h2 {
    font-size: 1.35rem !important;
    font-weight: 750 !important;
}

h3 {
    font-size: 1.02rem !important;
    font-weight: 700 !important;
}

p,
label,
.stMarkdown {
    color: var(--ink);
}

.eyebrow {
    color: var(--teal-dark);
    text-transform: uppercase;
    letter-spacing: .13em;
    font-size: .68rem;
    font-weight: 700;
    margin-bottom: .45rem;
}

.subtle {
    color: var(--muted);
    font-size: .88rem;
}

.metric-card {
    background: var(--white);
    border: 1px solid var(--line);
    border-radius: 13px;
    padding: 17px 18px 15px;
    min-height: 122px;
    box-shadow: 0 2px 8px rgba(24, 43, 43, .025);
}

.metric-label {
    color: var(--muted);
    font-size: .76rem;
    font-weight: 600;
    letter-spacing: .025em;
}

.metric-value {
    color: var(--ink);
    font-family: 'Manrope', sans-serif;
    font-size: 1.9rem;
    font-weight: 800;
    line-height: 1.35;
    margin-top: .28rem;
}

.metric-foot {
    color: var(--muted);
    font-size: .72rem;
    margin-top: .1rem;
}

.section-rule {
    border-top: 1px solid var(--line);
    margin: 1.15rem 0 1.35rem;
}

.panel {
    background: var(--white);
    border: 1px solid var(--line);
    border-radius: 13px;
    padding: 17px 19px;
}

.brand-mark {
    font-family: 'Manrope', sans-serif;
    font-weight: 800;
    font-size: 1.15rem;
    letter-spacing: -.04em;
    color: var(--ink);
}

.brand-sub {
    color: var(--muted);
    font-size: .69rem;
    letter-spacing: .12em;
    text-transform: uppercase;
}

[data-testid="stSidebar"] .stRadio label {
    font-size: .88rem;
}

.stButton button,
.stDownloadButton button {
    border-radius: 8px;
    border: 1px solid var(--teal);
    color: var(--teal-dark);
    background: transparent;
    font-weight: 600;
}

.stButton button:hover,
.stDownloadButton button:hover {
    border-color: var(--teal-dark);
    color: white;
    background: var(--teal-dark);
}

[data-testid="stAlert"] {
    border-radius: 10px;
}

[data-testid="stDataFrame"] {
    border: 1px solid var(--line);
    border-radius: 10px;
    overflow: hidden;
}

footer {
    visibility: hidden;
}

</style>
"""
