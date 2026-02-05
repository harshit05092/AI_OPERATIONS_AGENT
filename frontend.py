import streamlit as st
import requests

# --- CONFIGURATION ---
BACKEND_URL = "https://ai-operations-agent-1.onrender.com/api/analyze" 

# --- PAGE SETUP ---
st.set_page_config(page_title="Terminal UI", layout="wide")

# --- CUSTOM CSS (THE DARK MODE) ---
# This injects CSS to force a black background and white text
st.markdown("""
<style>
    /* Force entire app background to black */
    .stApp {
        background-color: #000000;
    }
    
    /* Force main header/toolbar to black (blends in) */
    header[data-testid="stHeader"] {
        background-color: #000000;
    }

    /* Force all text to white */
    h1, h2, h3, p, div, span, label {
        color: #FFFFFF !important;
        font-family: 'Courier New', Courier, monospace; /* Terminal vibe */
    }

    /* Chat Input Box Styling */
    .stTextInput > div > div > input {
        background-color: #111111;
        color: #00FF00; /* Hacker Green for typing */
        border: 1px solid #333333;
    }

    /* Chat Message Bubbles */
    .stChatMessage {
        background-color: #000000;
        border: 1px solid #333333; /* Subtle border to separate messages */
        border-radius: 5px;
    }
    
    /* User Message Specifics (Optional: Align right or different color) */
    [data-testid="chatAvatarIcon-user"] {
        background-color: #333333;
    }
</style>
""", unsafe_allow_html=True)

# --- MAIN INTERFACE ---

st.title(">_ AI_OPERATIONS_AGENT")

# Initialize Chat History
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display History
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Input Handling
if prompt := st.chat_input("Enter command..."):
    
    # 1. Show User Message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2. Call Backend API
    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        message_placeholder.markdown("`Processing...`")
        
        try:
            payload = {"query": prompt}
            response = requests.post(BACKEND_URL, json=payload)
            
            if response.status_code == 200:
                data = response.json()
                final_report = data.get("report", "No report generated.")
                message_placeholder.markdown(final_report)
                st.session_state.messages.append({"role": "assistant", "content": final_report})
            else:
                error_msg = f"❌ Error {response.status_code}: {response.text}"
                message_placeholder.markdown(error_msg)
        
        except Exception as e:
            message_placeholder.markdown(f"❌ Connection Error: {str(e)}")