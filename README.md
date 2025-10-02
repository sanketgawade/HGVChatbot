# Azure AD + Streamlit + Azure Blob Browser

A minimal Streamlit web app that authenticates with Azure Active Directory using `msal-streamlit-authentication` and lists blobs from an Azure Storage account (delegated user access).

## Prerequisites
- Python 3.9+
- Azure Subscription and Azure AD tenant
- An Azure Storage account with at least one container

## Azure Setup
1. Register an app in Azure AD:
   - Azure Portal → Azure Active Directory → App registrations → New registration
   - Name: e.g., `streamlit-storage-browser`
   - Supported account types: per your needs
   - Redirect URI: Web → `/` (you can keep `/` for local dev)
   - Save the `Application (client) ID` and your `Directory (tenant) ID`
2. API permissions:
   - Use the scope `https://storage.azure.com/.default` for Azure Storage
   - Grant admin consent if required
3. Assign Storage RBAC to users/groups:
   - Storage account → Access control (IAM)
   - Assign `Storage Blob Data Reader` to target users/groups

## Configure Environment
Set the following environment variables (locally, you can use a `.env` file or your shell):

- `AZURE_AD_CLIENT_ID`: your app registration client ID
- `AZURE_AD_TENANT_ID`: your tenant ID (or `common` for multi-tenant)
- `MSAL_REDIRECT_URI`: typically `/` for Streamlit
- `MSAL_POST_LOGOUT_REDIRECT_URI`: `/`
- `AZURE_STORAGE_ACCOUNT`: your storage account name
- `AZURE_STORAGE_CONTAINER`: the container to browse

## Run Locally
```bash
python -m venv .venv
. .venv/Scripts/activate  # PowerShell: . .venv/Scripts/Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Open the URL shown by Streamlit, sign in, and click "List blobs".

## Deploy to Azure App Service (Linux)
High level steps:
- Create a Web App (Python 3.10/3.11) and deploy this repository
- Set the environment variables above in App Service → Configuration → Application settings
- Set Startup Command to: `streamlit run app.py --server.port 8000 --server.address 0.0.0.0`
- Ensure your redirect URI matches the deployed URL path (usually `/`)

## Notes
- The app calls Blob REST List API using the bearer token returned by MSAL via the Streamlit component and shows the raw XML. You can replace this with SDK usage if you configure a proper `TokenCredential` flow.
- Users must have `Storage Blob Data Reader` or higher on the storage account or container.
