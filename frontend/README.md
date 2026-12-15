# Pehredar frontend

The frontend is a small Vite app that contains the approved A+B GUI direction:

- Public Watchtower Editorial marketing pages: `/`, `/product`, `/security`, `/developers`, `/about`, `/contact`
- User Security Console: `/#/app`
- Admin console: `/#/admin`
- User workspace views: `/#/app?view=traffic`, `review`, `policy`, `models`, and `integrations`

## Run locally

```powershell
cd frontend
npm install
npm run dev
```

Build a production bundle with `npm run build`. The current screens use realistic local fixture data and are structured so the API client can be connected to the existing FastAPI endpoints without changing the visual shell.
