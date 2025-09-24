import streamlit as st
from pathlib import Path
from dotenv import load_dotenv
import random
import tempfile
import os

from sqlalchemy import create_engine
from sqlalchemy import inspect as sa_inspect

from langchain_community.agent_toolkits.sql.base import create_sql_agent
from langchain_community.utilities import SQLDatabase
from langchain_community.callbacks.streamlit import StreamlitCallbackHandler
from langchain.agents import AgentType
from langchain_groq import ChatGroq

load_dotenv('.env')

st.set_page_config(page_title='SQL Agent',
                   page_icon='📨',
                   layout='wide',
                   initial_sidebar_state='expanded')

st.title('SQL Database Agent')

with st.sidebar:
    st.header('SQL Database Agent - Context Management', divider='rainbow')

    # Toggle: choose between MySQL and SQLite
    local_db_present = st.toggle('Connect to MySQL instead of SQLite?')

    uploaded_files = None
    if not local_db_present:   # only allow upload if NOT using MySQL
        uploaded_files = st.file_uploader(
            'Upload Your SQLite Database (.db):',
            type=['.db', 'sqlite'],
            key="sqlite_uploader"
        )

    st.info(
        """
        - Use **Plain English** to ask questions about your data  
        - Works with local **SQLite (.db)** or **MySQL** database  
        - Perfect for Quick Analysis  
        - NO SQL Skills Required  
        """
    )

    db_user = db_pass = db_name = db_host = db_port = None
    mysql_connect_pressed = False
    if local_db_present:
        st.header('MySQL Configuration', divider='rainbow')
        db_user = st.text_input("MySQL Username", value="root")
        db_pass = st.text_input("MySQL Password", type="password")
        db_name = st.text_input("Database Name", value="testdb")
        db_host = st.text_input("Host", value="127.0.0.1")
        db_port = st.number_input("Port", value=3306)
        mysql_connect_pressed = st.button("Connect to MySQL")

    st.header('Agent Configuration', divider='rainbow')
    st.info('You can get your API key from https://console.groq.com/keys')
    groq_key = os.getenv('GROQ_API_KEY') or st.text_input('Your Groq API Key')

    options = ['openai/gpt-oss-20b', 'groq/compound', 'gemma2-9b-it', 'openai/gpt-oss-120b']
    index = random.randint(0, len(options)-1)
    selected_model = st.selectbox('LLM Model', options=options, index=index)

# ---- Validate API key ----
if not groq_key:
    st.warning('API Key not valid. Please provide a Valid API Key')
    st.stop()

connection_success = False
connection_error = ""
sample_tables = []
engine = None
db_uri = None

try:
    if uploaded_files and not local_db_present:  # ---- Case 1: SQLite uploaded ----
        t = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        t.write(uploaded_files.read())
        t.flush()
        t.close()

        db_file_path = t.name
        db_uri = f"sqlite:///{db_file_path}"
        engine = create_engine(db_uri)
        st.toast("SQLite file uploaded ✅", icon='🎉')

    elif local_db_present and mysql_connect_pressed:  # ---- Case 2: MySQL connection ----
        if db_user and db_pass and db_name:
            db_uri = f"mysql+pymysql://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
            engine = create_engine(db_uri)
            st.toast("Connected to MySQL ✅", icon='🐬')
        else:
            st.warning("Please provide complete MySQL credentials.")
            st.stop()
    elif local_db_present and not mysql_connect_pressed:
        st.info("Press **Connect to MySQL** after entering credentials.")
        st.stop()
    else:
        st.warning("Please upload a SQLite file or toggle MySQL.")
        st.stop()

    # Test connection
    inspector = sa_inspect(engine)
    sample_tables = inspector.get_table_names()
    connection_success = True

except Exception as e:
    connection_success = False
    connection_error = str(e)
    st.error(f"Connection failed: {connection_error}")
    

if connection_success:
    with st.sidebar:
        st.success(f"Connected successfully. Tables: {sample_tables}")
        

@st.cache_resource(ttl=3600)
def get_database(uri: str) -> SQLDatabase:
    return SQLDatabase.from_uri(uri)

db = get_database(db_uri)

if 'llm' not in st.session_state:
    st.session_state.llm = ChatGroq(name=selected_model,api_key=groq_key)

if 'agent' not in st.session_state:
    agent = create_sql_agent(llm=st.session_state.llm,
                             db=db,
                             agent_type=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
                             handle_parsing_errors=True)

tab_chat, tab_preview = st.tabs["Chat with DB", "Quick Preview"]

with tab_preview:
    pass
