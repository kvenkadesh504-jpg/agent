"""News page: Top 2 International and Top 2 India news headlines."""

import streamlit as st

import app_helpers

with st.skeleton(height=200):
    try:
        brief = app_helpers.load_brief()
    except Exception as exc:
        st.error(str(exc), title="Could not load brief")
        st.stop()

    news = brief["news"]
    intl_items = news.get("international", [])
    india_items = news.get("india", [])

    col_intl, col_india = st.columns(2)

    with col_intl:
        with st.container(border=True, height="stretch"):
            st.subheader("International news", icon=":material/public:", anchor=False)
            if not intl_items:
                st.info("News unavailable today", icon=":material/info:")
            else:
                for item in intl_items:
                    st.markdown(f"**[{item['title']}]({item['link']})**")
                    st.write(item["summary"])
                    st.caption(f"Source: {item['source']}")

    with col_india:
        with st.container(border=True, height="stretch"):
            st.subheader("India news", icon=":material/flag:", anchor=False)
            if not india_items:
                st.info("News unavailable today", icon=":material/info:")
            else:
                for item in india_items:
                    st.markdown(f"**[{item['title']}]({item['link']})**")
                    st.write(item["summary"])
                    st.caption(f"Source: {item['source']}")
