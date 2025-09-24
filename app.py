import streamlit as st
from dotenv import load_dotenv
import tempfile
import os
import pandas as pd

from sqlalchemy import create_engine
from sqlalchemy import inspect as sa_inspect

from langchain_community.callbacks.streamlit import StreamlitCallbackHandler
from langchain_community.agent_toolkits.sql.base import create_sql_agent
from langchain_community.utilities import SQLDatabase
from langchain.agents import AgentType
from langchain.memory import ConversationSummaryMemory as csa
from langchain_groq import ChatGroq

# -----------------------
# Setup
# -----------------------
load_dotenv(".env")

st.set_page_config(
    page_title="SQL Agent",
    page_icon="📨",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📨 SQL Database Agent")

# -----------------------
# Sidebar (inputs)
# -----------------------
with st.sidebar:
    st.header("⚙️ SQL Database Agent - Context Management", divider="rainbow")

    # Choose MySQL or SQLite
    local_db_present = st.checkbox("🔌 Connect to MySQL instead of SQLite?")

    uploaded_files = None
    if not local_db_present:
        uploaded_files = st.file_uploader(
            "📂 Upload Your SQLite Database (.db)",
            type=[".db", "sqlite"],
            key="sqlite_uploader",
        )

    st.info(
        """
        📝 Instructions:  
        - Use **Plain English** to ask questions about your data  
        - Works with **SQLite (.db)** or **MySQL**  
        - Great for quick analysis  
        - ❌ No SQL required  
        """
    )

    # MySQL inputs
    db_user = db_pass = db_name = db_host = db_port = None
    mysql_connect_pressed = False
    if local_db_present:
        st.header("🐬 MySQL Configuration", divider="rainbow")
        db_user = st.text_input("👤 MySQL Username", value="root")
        db_pass = st.text_input("🔑 MySQL Password", type="password")
        db_name = st.text_input("🗄️ Database Name", value="testdb")
        db_host = st.text_input("🌐 Host", value="127.0.0.1")
        db_port = st.number_input("🔌 Port", value=3306)
        mysql_connect_pressed = st.button("🚀 Connect to MySQL")

    st.header("🤖 Agent Configuration", divider="rainbow")
    st.info("🔑 Get your API key from https://console.groq.com/keys")
    groq_key = os.getenv("GROQ_API_KEY") or st.text_input("Enter Your Groq API Key")

    options = ["llama-3.3-70b-versatile"]
    selected_model = st.selectbox("Select LLM Model", options=options, index=0)
    
    st.header('Agent Configuration', divider='rainbow')
    reasoning = st.toggle('Agent Reasoning', help="Allows the Agent to Display it's Reasoning in the UI")
# ---- Require API key ----
if not groq_key:
    st.warning("⚠️ Please provide a valid API Key to continue")
    st.stop()

# -----------------------
# Connection Handling
# -----------------------
connection_success = False
sample_tables = []

if uploaded_files and not local_db_present:
    # ---- SQLite uploaded ----
    t = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    t.write(uploaded_files.read())
    t.flush()
    t.close()

    db_uri = f"sqlite:///{t.name}"
    st.session_state.db_uri = db_uri
    st.session_state.engine = create_engine(db_uri)
    st.toast("SQLite file uploaded ✅", icon="🎉")

elif local_db_present and mysql_connect_pressed:
    # ---- MySQL connection ----
    if db_user and db_pass and db_name:
        db_uri = f"mysql+pymysql://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
        st.session_state.db_uri = db_uri
        st.session_state.engine = create_engine(db_uri)
        st.toast("Connected to MySQL ✅", icon="🐬")
    else:
        st.warning("⚠️ Please provide complete MySQL credentials.")
        st.stop()

elif "db_uri" not in st.session_state or "engine" not in st.session_state:
    st.warning("⚠️ Please upload a SQLite file or connect to MySQL.")
    st.stop()

# Always reuse persistent connection
engine = st.session_state.engine
db_uri = st.session_state.db_uri

# Test connection
try:
    inspector = sa_inspect(engine)
    sample_tables = inspector.get_table_names()
    connection_success = True
    st.toast('Connection Sucessful',icon='✅')
except Exception as e:
    connection_success = False
    st.error(f"❌ Connection failed: {e}")


# -----------------------
# Cached SQLDatabase
# -----------------------
@st.cache_resource(ttl=3600)
def get_database(uri: str) -> SQLDatabase:
    return SQLDatabase.from_uri(uri)


db = None
if connection_success and db_uri:
    db = get_database(db_uri)
    st.toast('Connection Sucessful',icon='✅')

# -----------------------
# LLM + Agent
# -----------------------
llm = ChatGroq(model=selected_model, api_key=groq_key)

if "memory" not in st.session_state:
    st.session_state.memory = csa(
        llm=llm, memory_key="chat_history", return_messages=True
    )

# ---- Custom system prompt for DataFrame outputs ----
dataframe_prompt = """
You are an AI SQL agent. 
Your task is to always return results in a pandas DataFrame-like structure:
- If the result is tabular data: return it as a DataFrame with proper columns.  
- If the result is a single number: wrap it in a one-row DataFrame.  
- If the result is text: wrap it in a DataFrame with a single column called 'answer'.  
Do not provide long explanations unless asked explicitly. 
Always output concise tabular results.
"""

if connection_success and db is not None:
    if "agent" not in st.session_state:
        st.session_state.agent = create_sql_agent(
            llm=llm,
            db=db,
            agent_type=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
            handle_parsing_errors=True,
            verbose=True,
            memory=st.session_state.memory,
            allow_tool_calls=True,
            agent_kwargs={"system_message": dataframe_prompt, "tool_choice": "auto"},
        )

# -----------------------
# UI Tabs
# -----------------------
tab_chat, tab_preview, tab_schema = st.tabs(
    ["💬 Chat with DB", "👁️ Quick Preview", "📑 Schema Preview"]
)

# -----------------------
# TAB: PREVIEW
# -----------------------
with tab_preview:
    st.caption("👁️ Browse a Table before Chatting with the agent")
    sel_table = None
    limit = 20
    if sample_tables:
        sel_table = st.selectbox("Select a Table for Preview", options=sample_tables)
        limit = st.slider("Rows to Show", 5, 200, 20, 5)

    if st.button("🔍 Show Preview"):
        if not connection_success or engine is None:
            st.error("❌ No DB connection available for preview.")
        elif not sel_table:
            st.error("⚠️ No table selected to preview.")
        else:
            try:
                sql = f"SELECT * FROM `{sel_table}` LIMIT {int(limit)}"
                with engine.connect() as conn:
                    df = pd.read_sql(sql, conn)

                st.dataframe(df, use_container_width=True)
                st.toast(f"Previewing {sel_table}", icon="📡")

            except Exception as e:
                st.error(f"❌ Error while previewing table: {e}")

# -----------------------
# TAB: SCHEMA
# -----------------------
with tab_schema:
    st.caption("📑 Explore the database schema")
    if st.checkbox("Show Database Schema (Tables & Columns)", value=False):
        try:
            inspector = sa_inspect(engine)
            schema = {
                t: [c["name"] for c in inspector.get_columns(t)] for t in sample_tables
            }
            st.json(schema)
        except Exception as e:
            st.error(f"❌ Schema extraction failed: {e}")

# -----------------------
# TAB: CHAT
# -----------------------
with tab_chat:
    st.subheader("Ask questions about your database")

    # Session history controls
    st.sidebar.header("Session History Management", divider="rainbow")
    if "messages" not in st.session_state or st.sidebar.button(
        "Clear History", help="Wipes entire Chat History for privacy of new session"
    ):
        st.session_state.messages = []

    # ---- Chat container (scrollable) ----
    chat_container = st.container()

    # Render messages
    with chat_container:
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                if msg["type"] == "text":
                    st.markdown(msg["content"])
                elif msg["type"] == "dataframe":
                    st.dataframe(msg["content"], use_container_width=True)

    # ---- Input bar at bottom ----
    user_query = st.chat_input(
        "Ask your question here about the database", key="chat_input"
    )

    if user_query:
        # Display user message
        st.chat_message("user").write(user_query)
        st.session_state.messages.append(
            {"role": "user", "type": "text", "content": user_query}
        )

        # Assistant response
        with st.chat_message("assistant"):
            with st.spinner("Thinking.....", show_time=True):
                callback = StreamlitCallbackHandler(st.container())
                if reasoning:
                    result = st.session_state.agent.invoke(
                        {"input": user_query}, config={"callbacks": [callback]}
                    )
                result = st.session_state.agent.invoke(
                    {"input": user_query},
                )
            
                answer = (
                    result["output"]
                    if isinstance(result, dict) and "output" in result
                    else str(result)
                )

                # Try to interpret as DataFrame
                try:
                    if isinstance(answer, pd.DataFrame):
                        st.dataframe(answer, use_container_width=True)
                        st.session_state.messages.append(
                            {
                                "role": "assistant",
                                "type": "dataframe",
                                "content": answer,
                            }
                        )
                    else:
                        # fallback: render as markdown
                        st.markdown(answer)
                        st.session_state.messages.append(
                            {"role": "assistant", "type": "text", "content": answer}
                        )
                except Exception:
                    st.markdown(answer)
                    st.session_state.messages.append(
                        {"role": "assistant", "type": "text", "content": answer}
                    )