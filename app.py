import os
import json
import streamlit as st
from msal_streamlit_authentication import msal_authentication
import requests
import xml.etree.ElementTree as ET
from datetime import datetime

# Configuration via environment variables
CLIENT_ID = os.getenv("AZURE_AD_CLIENT_ID", "")
TENANT_ID = os.getenv("AZURE_AD_TENANT_ID", "common")
REDIRECT_URI = os.getenv("MSAL_REDIRECT_URI", "/")
POST_LOGOUT_REDIRECT_URI = os.getenv("MSAL_POST_LOGOUT_REDIRECT_URI", "/")

# Storage config
STORAGE_ACCOUNT_NAME = os.getenv("AZURE_STORAGE_ACCOUNT", "")
STORAGE_CONTAINER = os.getenv("AZURE_STORAGE_CONTAINER", "")

# Required delegated scope for Azure Storage (Blob) user access
STORAGE_SCOPE = "https://storage.azure.com/user_impersonation"

st.set_page_config(page_title="Azure AD Login + Storage Browser", page_icon="🔐", layout="centered")

st.title("🔐 Azure AD Login → 📦 Azure Storage Browser")

if not CLIENT_ID or not STORAGE_ACCOUNT_NAME:
    st.warning(
        "Environment not configured. Set AZURE_AD_CLIENT_ID and AZURE_STORAGE_ACCOUNT.")


def get_auth():
    return msal_authentication(
        auth={
            "clientId": CLIENT_ID,
            "authority": f"https://login.microsoftonline.com/{TENANT_ID}",
            "redirectUri": REDIRECT_URI,
            "postLogoutRedirectUri": POST_LOGOUT_REDIRECT_URI,
        },
        cache={
            "cacheLocation": "sessionStorage",
            "storeAuthStateInCookie": False,
        },
        login_request={
            # Use resource-specific consent for Azure Storage
            "scopes": [STORAGE_SCOPE],
        },
        logout_request={}
    )


def list_blobs_with_token(access_token: str, account_name: str, container_name: str):
    if not container_name:
        return (False, "AZURE_STORAGE_CONTAINER not set", [])
    base_url = f"https://{account_name}.blob.core.windows.net/{container_name}?restype=container&comp=list"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "x-ms-version": "2021-12-02",
    }
    resp = requests.get(base_url, headers=headers, timeout=15)
    if resp.status_code != 200:
        return (False, f"Failed listing blobs: {resp.status_code} {resp.text}", [])

    try:
        root = ET.fromstring(resp.text)
        blobs_node = root.find("Blobs")
        blob_rows = []
        if blobs_node is not None:
            for b in blobs_node.findall("Blob"):
                name = (b.findtext("Name") or "").strip()
                props = b.find("Properties")
                last_modified = props.findtext("Last-Modified") if props is not None else None
                content_length = props.findtext("Content-Length") if props is not None else None
                content_type = props.findtext("Content-Type") if props is not None else None
                try:
                    size_bytes = int(content_length) if content_length else None
                except ValueError:
                    size_bytes = None
                try:
                    last_modified_dt = (
                        datetime.strptime(last_modified, "%a, %d %b %Y %H:%M:%S %Z")
                        if last_modified else None
                    )
                except Exception:
                    last_modified_dt = None
                blob_rows.append({
                    "name": name,
                    "size_bytes": size_bytes,
                    "last_modified": last_modified_dt or last_modified,
                    "content_type": content_type,
                })
        return (True, None, blob_rows)
    except ET.ParseError:
        return (False, "Unable to parse blob list XML response.", [])


def download_blob_with_token(access_token: str, account_name: str, container_name: str, blob_name: str):
    url = f"https://{account_name}.blob.core.windows.net/{container_name}/{blob_name}"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "x-ms-version": "2021-12-02",
    }
    resp = requests.get(url, headers=headers, timeout=30)
    if resp.status_code == 200:
        content_type = resp.headers.get("Content-Type", "application/octet-stream")
        return (True, None, resp.content, content_type)
    return (False, f"Failed to download blob: {resp.status_code} {resp.text}", None, None)


auth_result = get_auth()

if not auth_result:
    st.info("Please sign in with your Azure AD account to continue.")
    st.stop()

account = auth_result.get("account", {})
id_token_claims = auth_result.get("idTokenClaims", {})
access_token = auth_result.get("accessToken")

st.success(f"Signed in as {account.get('name') or account.get('username')}")

with st.expander("Token details (debug)"):
    st.write({
        "tenant": TENANT_ID,
        "scopes": STORAGE_SCOPE,
        "account": account,
        "id_token_claims": id_token_claims,
    })

st.subheader("Container")
st.write(f"Account: `{STORAGE_ACCOUNT_NAME}`")
st.write(f"Container: `{STORAGE_CONTAINER or '(set AZURE_STORAGE_CONTAINER)'}`")

# Initialize session state containers
if "blobs" not in st.session_state:
    st.session_state.blobs = None
if "selected_blob" not in st.session_state:
    st.session_state.selected_blob = None
if "download_ready" not in st.session_state:
    st.session_state.download_ready = None  # dict with keys: name, data, mime

# Action: List blobs (stores in session)
if st.button("List blobs"):
    if not access_token:
        st.error("No access token found. Ensure scope consent succeeded.")
    else:
        ok, err, rows = list_blobs_with_token(access_token, STORAGE_ACCOUNT_NAME, STORAGE_CONTAINER)
        if not ok:
            st.error(err)
            st.session_state.blobs = []
        else:
            st.session_state.blobs = rows or []
            st.session_state.download_ready = None
            if st.session_state.blobs:
                st.session_state.selected_blob = st.session_state.blobs[0]["name"]

# Render current blobs/table if present
rows = st.session_state.get("blobs")
if rows is not None:
    if not rows:
        st.info("No blobs found.")
    else:
        # Cache for downloaded blobs across reruns
        if "download_cache" not in st.session_state:
            st.session_state.download_cache = {}

        # Header row
        h1, h2, h3, h4 = st.columns([6, 2, 3, 3])
        h1.markdown("**Name**")
        h2.markdown("**Size (bytes)**")
        h3.markdown("**Last Modified**")
        h4.markdown("**Download**")

        # Per-row controls with per-row download button
        for r in rows:
            name = r.get("name") or ""
            size_bytes = r.get("size_bytes")
            last_mod = r.get("last_modified")
            c1, c2, c3, c4 = st.columns([6, 2, 3, 3])
            c1.write(name)
            c2.write(size_bytes if size_bytes is not None else "-")
            c3.write(str(last_mod) if last_mod else "-")

            cache = st.session_state.download_cache
            cache_entry = cache.get(name)
            if cache_entry is None:
                # Prepare button fetches and caches content
                if c4.button("Prepare", key=f"prep_{name}"):
                    dok, derr, content, ctype = download_blob_with_token(
                        access_token,
                        STORAGE_ACCOUNT_NAME,
                        STORAGE_CONTAINER,
                        name,
                    )
                    if not dok:
                        c4.error("Err")
                        st.error(derr)
                    else:
                        cache[name] = {
                            "data": content,
                            "mime": ctype or "application/octet-stream",
                        }
                        st.rerun()
            else:
                c4.download_button(
                    label="Download",
                    data=cache_entry["data"],
                    file_name=name,
                    mime=cache_entry["mime"],
                    key=f"dl_{name}",
                )


