import streamlit as st


def apply_sidebar_styles():
    """
    EDU-BRIDGE - Sidebar Dropdown Visibility Fix
    Fixes white-text-on-white-background issue in Streamlit selectbox.
    Ensures ALL input fields have visible text - COMPREHENSIVE FIX
    """
    st.markdown(
        """
        <style>
        /* 1. SELECTBOX - Selected Value Text */
        [data-baseweb="select"] span,
        [data-baseweb="select"] div,
        [data-baseweb="select"] input,
        .stSelectbox div[data-baseweb="select"] > div {
            color: #000000 !important;
            background-color: #ffffff !important;
        }

        /* 2. DROPDOWN MENU - List Items */
        [data-baseweb="menu"],
        [data-baseweb="menu"] ul,
        [data-baseweb="menu"] li,
        [data-baseweb="menu"] li div,
        [data-baseweb="menu"] li span,
        [role="option"],
        [role="listbox"] {
            color: #000000 !important;
            background-color: #ffffff !important;
        }

        /* 3. HOVER EFFECT - Blue highlight on hover */
        [data-baseweb="menu"] li:hover,
        [role="option"]:hover {
            background-color: #1d4ed8 !important;
            color: #ffffff !important;
            cursor: pointer;
        }

        /* 4. ACTIVE / SELECTED ITEM */
        [aria-selected="true"],
        [data-baseweb="menu"] li[aria-selected="true"] {
            background-color: #dbeafe !important;
            color: #1e3a8a !important;
            font-weight: 600 !important;
        }

        /* 5. SIDEBAR - Full Background Fix */
        section[data-testid="stSidebar"] {
            background-color: #f0f4ff !important;
        }

        /* 6. SELECTBOX BORDER - Visible outline */
        [data-baseweb="select"] > div {
            border: 2px solid #2563eb !important;
            border-radius: 8px !important;
            background-color: #ffffff !important;
        }

        /* 7. DROPDOWN ARROW ICON */
        [data-baseweb="select"] svg {
            fill: #000000 !important;
        }

        /* 8. POPOVER / DROPDOWN CONTAINER */
        [data-baseweb="popover"],
        [data-baseweb="popover"] > div {
            background-color: #ffffff !important;
            border: 1px solid #93c5fd !important;
            border-radius: 8px !important;
            box-shadow: 0 4px 16px rgba(37, 99, 235, 0.15) !important;
        }
        
        /* 9. ALL INPUT FIELDS - AGGRESSIVE VISIBILITY */
        input[type="text"],
        input[type="password"],
        input[type="email"],
        input[type="number"],
        textarea,
        select {
            color: #000000 !important;
            background-color: #ffffff !important;
            caret-color: #000000 !important;
        }
        
        input::placeholder {
            color: #666666 !important;
        }
        
        /* 10. STREAMLIT INPUT COMPONENTS */
        .stTextInput input,
        .stTextArea textarea,
        .stPasswordInput input,
        .stNumberInput input,
        .stDateInput input,
        .stTimeInput input,
        .stSelectbox div {
            color: #000000 !important;
            background-color: #ffffff !important;
        }
        
        /* 11. FORM ELEMENTS */
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input,
        [data-testid="stDateInput"] input,
        [data-testid="stTimeInput"] input,
        [data-testid="stPasswordInput"] input {
            color: #000000 !important;
            background-color: #ffffff !important;
            caret-color: #000000 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
