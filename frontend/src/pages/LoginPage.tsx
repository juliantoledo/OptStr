export default function LoginPage() {
  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 flex flex-col items-center justify-center">
      <div className="max-w-sm w-full px-6 space-y-8">
        <div className="text-center">
          <h1 className="text-3xl font-bold tracking-tight">OptStr</h1>
          <p className="text-sm text-gray-500 mt-1">Options strategy tracker</p>
        </div>

        <div className="rounded-xl bg-gray-900 border border-gray-800 p-6 space-y-4">
          <p className="text-sm text-gray-400 text-center">
            Sign in to manage your covered calls and cash-secured puts.
          </p>
          <a
            href="/api/auth/login"
            className="flex items-center justify-center gap-3 w-full rounded-lg bg-white text-gray-900 font-medium py-2.5 px-4 hover:bg-gray-100 transition-colors"
          >
            <GoogleIcon />
            Sign in with Google
          </a>
        </div>
      </div>
    </div>
  )
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844c-.209 1.125-.843 2.078-1.796 2.717v2.258h2.908c1.702-1.567 2.684-3.875 2.684-6.615z"
      />
      <path
        fill="#34A853"
        d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.258c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332C2.438 15.983 5.482 18 9 18z"
      />
      <path
        fill="#FBBC05"
        d="M3.964 10.707A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.707V4.961H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.039l3.007-2.332z"
      />
      <path
        fill="#EA4335"
        d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0 5.482 0 2.438 2.017.957 4.961L3.964 6.293C4.672 4.166 6.656 3.58 9 3.58z"
      />
    </svg>
  )
}
