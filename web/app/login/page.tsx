"use client";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { login, register } from "@/lib/api";
export default function LoginPage() {
 const router=useRouter(); const [email,setEmail]=useState(""); const [password,setPassword]=useState("");
 const [create,setCreate]=useState(false); const [busy,setBusy]=useState(false); const [error,setError]=useState("");
 const submit=async(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();setBusy(true);setError("");
  try {if(create)await register(email,password);await login(email,password);router.replace("/revisions");}
  catch(err){setError(err instanceof Error?err.message:"احراز هویت ناموفق بود.");}finally{setBusy(false);}};
 return <main className="mx-auto max-w-md space-y-5"><div><p className="text-sm font-semibold uppercase tracking-widest text-accent">Account</p>
  <h1 className="mt-2 text-3xl font-bold text-ink">{create?"Create account":"Login"}</h1>
  <p className="mt-2 text-sm text-muted">برای دسترسی به پروژه‌ها و بازنگری‌ها وارد حساب شوید.</p></div>
  <form className="panel space-y-4 p-5" onSubmit={submit}>
   <label className="block text-sm font-semibold">Email<input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" type="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label>
   <label className="block text-sm font-semibold">Password<input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" type="password" minLength={8} required value={password} onChange={e=>setPassword(e.target.value)}/></label>
   {error&&<p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
   <button className="primary-button w-full" disabled={busy}>{busy?"Please wait…":create?"Register":"Login"}</button>
   <button type="button" className="w-full text-sm text-muted underline" onClick={()=>{setCreate(v=>!v);setError("");}}>{create?"Already have an account? Login":"New here? Create an account"}</button>
  </form></main>;
}
