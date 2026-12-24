"""CabinMate screen. It only talks to the protected backend, so all security rules still apply."""
import os

import httpx
import streamlit as st

API = os.getenv("CABINMATE_API", "http://localhost:8000")

CAR_ART = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 200">
<ellipse cx="212" cy="170" rx="190" ry="9" fill="#000" opacity="0.12"/>
<path d="M128 92 Q140 42 196 38 L238 38 Q288 42 310 92 Z" fill="#7f1d1d"/>
<path d="M144 88 Q154 52 196 49 L207 49 L207 88 Z M217 49 L238 49 Q276 52 295 88 L217 88 Z"
 fill="#e0f2fe" stroke="#d4af37" stroke-width="3"/>
<path d="M28 140 Q26 108 62 100 Q96 88 128 90 L312 90 Q372 92 392 122 Q400 134 396 146
 L28 146 Z" fill="#991b1b"/>
<path d="M44 116 Q120 104 380 114" fill="none" stroke="#d4af37" stroke-width="3"/>
<path d="M50 150 Q54 104 100 104 Q146 104 150 150 Z M274 150 Q278 104 324 104
 Q370 104 374 150 Z" fill="#450a0a"/>
<rect x="146" y="140" width="132" height="9" rx="4" fill="#9ca3af"/>
<g fill="#111827"><circle cx="100" cy="146" r="30"/><circle cx="324" cy="146" r="30"/></g>
<g fill="#f3f4f6"><circle cx="100" cy="146" r="20"/><circle cx="324" cy="146" r="20"/></g>
<g fill="#9ca3af"><circle cx="100" cy="146" r="11"/><circle cx="324" cy="146" r="11"/></g>
<circle cx="42" cy="118" r="9" fill="#fde68a" stroke="#d4af37" stroke-width="3"/>
<rect x="388" y="130" width="14" height="14" rx="3" fill="#dc2626"/>
<rect x="18" y="142" width="26" height="9" rx="4" fill="#d1d5db"/>
<rect x="386" y="148" width="24" height="8" rx="4" fill="#d1d5db"/>
<rect x="222" y="100" width="18" height="4" rx="2" fill="#d1d5db"/>
</svg>"""

STYLE = """<style>
.hero {background: linear-gradient(120deg, #111827, #1e3a8a); color: #fff;
       padding: 1.4rem 1.8rem; border-radius: 16px; margin-bottom: 1rem;}
.hero h1 {color: #fff; margin: 0; padding: 0; font-size: 2.2rem;}
.hero p {margin: .3rem 0 0; color: #dbeafe;}
.botbar {background: #1e3a8a; color: #fff; border-radius: 10px; padding: .55rem .8rem;
         font-weight: 600;}
.botbar span {font-weight: 400; font-size: .8rem; color: #bbf7d0; margin-left: .4rem;}
</style>"""

st.set_page_config(page_title="CabinMate", page_icon="🚗", layout="wide")
BOT_BAR = '<div class="botbar">🤖 CabinMate Assistant<span>● {}</span></div>'
state = st.session_state
state.setdefault("token", None)
state.setdefault("messages", [])
state.setdefault("car", None)


def call(path, body=None):
    """Return the response data, or None after showing the error."""
    headers = {"Authorization": f"Bearer {state.token}"} if state.token else {}
    try:
        response = httpx.request("POST" if body is not None else "GET", API + path,
                                 json=body, headers=headers, timeout=120)
        data = response.json()
    except (httpx.HTTPError, ValueError):
        st.error(f"Cannot reach the CabinMate backend at {API}.")
        return None
    if response.status_code == 401 and path != "/login":
        state.token, state.car, state.messages = None, None, []
        state.notice = "Your session expired. Please log in again."
        st.rerun()
    if response.is_error:
        st.error(str(data.get("detail", response.status_code)))
        return None
    return data


st.markdown(STYLE, unsafe_allow_html=True)
st.markdown("""<div class="hero"><h1>🚗 CabinMate</h1>
<p>Talk to your car from anywhere. An AI agent prototype with a simulated vehicle.</p></div>""",
            unsafe_allow_html=True)


def about():
    story, profile = st.columns([2, 1], gap="large")
    with story:
        st.subheader("What is this project?")
        st.write("CabinMate lets you check and control a car by chatting. A language model "
                 "chooses the right tool, and rules written in code decide what is allowed. "
                 "The car is simulated: no real vehicle is connected.")
        st.subheader("What problem does it address?")
        st.write("An AI assistant can understand a question like 'Is my car locked?', but it "
                 "needs a standard and controlled way to reach the car. CabinMate explores this "
                 "with MCP tools, agent-to-agent (A2A) communication, login roles and a "
                 "confirmation step before unlocking.")
        st.subheader("How it works")
        st.code("You -> Login -> AI agent -> MCP tools -> Safety rules -> Simulated car\n"
                "                    MCP tool check_weather -> A2A -> Weather agent",
                language=None)
        st.subheader("Skills used in this project")
        st.markdown(
            "- **AI agents:** LLM tool calling, open-weight models through Groq\n"
            "- **Protocols:** MCP (Model Context Protocol), A2A\n"
            "- **Backend:** Python, FastAPI, REST, JSON\n"
            "- **Security:** JWT login, role-based access, rate limiting\n"
            "- **Quality:** pytest, 30-request evaluation set\n"
            "- **Interface:** Streamlit")
    with profile:
        if not state.token:
            st.image(CAR_ART, width="stretch")
        st.subheader("About me")
        st.markdown("**Saijaya Rami Reddy Chilekampalli**")
        st.write("M.Sc. student in Internet of Things and Smart Systems at Westsächsische "
                 "Hochschule Zwickau, Germany. My background covers machine learning, "
                 "computer vision, IoT and AI agents.")
        st.link_button("LinkedIn", "https://www.linkedin.com/in/"
                       "saijaya-rami-reddy-chilekampalli-71b175170/", width="stretch")
        st.link_button("GitHub", "https://github.com/sac23nht", width="stretch")
        st.link_button("Portfolio", "https://sac23nht.github.io/Saijaya-Portfolio/",
                       width="stretch")


def show_message(message):
    with st.chat_message(message["role"]):
        st.text(message["content"])
        if message.get("tools"):
            st.caption("Tools used: " + ", ".join(message["tools"]))


@st.dialog("🔐 Permission needed", dismissible=False)
def ask_permission():
    """Human in the loop: the agent asked to unlock, and only the owner can decide."""
    st.write("CabinMate wants to **unlock the doors**.")
    st.caption("Nothing happens until you decide. The request expires after 60 seconds.")
    allow, deny = st.columns(2)
    path = None
    if allow.button("🔓 Confirm unlock", type="primary", width="stretch"):
        path = "/confirm-unlock"
    if deny.button("Deny", width="stretch"):
        path = "/deny-unlock"
    if path:
        data = call(path, {})
        if data:
            state.car = data["car"]
            state.messages.append({"role": "assistant", "content": data["reply"]})
            st.rerun()


def assistant():
    if not state.token:
        if "notice" in state:
            st.info(state.pop("notice"))
        _, middle, _ = st.columns([1, 1.2, 1])
        with middle, st.container(border=True):
            st.markdown(BOT_BAR.format("locked"), unsafe_allow_html=True)
            with st.chat_message("assistant"):
                st.write("Hi! Enter your password below, then you can chat with me.")
            with st.form("login", border=False):
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Start chat", width="stretch") and password:
                    with st.spinner("Logging in. The first visit can take a minute..."):
                        data = call("/login", {"password": password})
                    if data:
                        state.token, state.role = data["token"], data["role"]
                        state.car = None
                        st.rerun()
        return

    if state.car is None:
        data = call("/status")
        state.car = data["car"] if data else None

    car_side, chat_side = st.columns([1.5, 1], gap="large")

    with chat_side, st.container(border=True):
        st.markdown(BOT_BAR.format("online"), unsafe_allow_html=True)
        box = st.container(height=300, border=False)
        prompt = st.chat_input("Type a message...", max_chars=500)
        with box:
            with st.chat_message("assistant"):
                st.write("Hi! Ask me about your car, for example: Is my car locked?")
            for message in state.messages:
                show_message(message)
            if prompt:
                history = [{"role": m["role"], "content": m["content"][:2000]}
                           for m in state.messages[-6:]]
                show_message({"role": "user", "content": prompt})
                with st.spinner("Typing..."):
                    data = call("/chat", {"message": prompt, "history": history})
                if data:
                    answer = {"role": "assistant", "content": data["reply"], "tools": data["tools"]}
                    state.messages += [{"role": "user", "content": prompt}, answer]
                    state.car = data["car"]
                    show_message(answer)

    with car_side:
        st.image(CAR_ART, width=420)
        access = "full control" if state.role == "owner" else "read only"
        st.markdown(f"**Logged in as {state.role}** ({access})")
        car = state.car
        if car:
            left, right = st.columns(2)
            left.metric("Doors", "Locked" if car["locked"] else "Unlocked")
            right.metric("Windows", "Open" if car["windows_open"] else "Closed")
            left.metric("Cabin", f"{car['cabin_temp_c']:g} °C")
            right.metric("Climate", f"{car['target_temp_c']:g} °C" if car["climate_on"] else "Off")
            left.metric("Battery", f"{car['battery_percent']}%")
            right.metric("Charging", "Yes" if car["charging"] else "No")
            st.progress(car["battery_percent"] / 100)
            refresh, logout = st.columns(2)
        if refresh.button("Refresh"):
            state.car = None
            st.rerun()
        if logout.button("Log out"):
            call("/logout", {})
            state.token, state.car, state.messages = None, None, []
            st.rerun()

    if car and car["unlock_waiting_for_confirmation"] and state.role == "owner":
        ask_permission()


assistant()
st.divider()
about()  # same page, below the chatbot; visible without logging in
