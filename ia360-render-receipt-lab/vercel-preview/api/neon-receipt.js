'use strict';
// Endpoint-only integration for the existing IA 360 protected preview.
// Never expose the Neon URL or database credential to a browser or Vercel.
const {createHash}=require('node:crypto');
const target='https://sjm-ia360-neon-reader-1612.onrender.com/api/kairos-diagnostic';
const id='kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185';
const receipt='8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e';
module.exports=async function(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({state:'read_only',dispatchAuthorized:false});
 if(process.env.VERCEL_ENV!=='preview')return res.status(403).json({state:'denied'});
 const token=req.headers['x-vercel-oidc-token']??process.env.VERCEL_OIDC_TOKEN;
 if(typeof token!=='string'||token.length>8192||! /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token))return res.status(503).json({state:'unconfirmed'});
 try{
   const response=await fetch(target,{method:'GET',headers:{Authorization:'Bearer '+token},redirect:'error',cache:'no-store',signal:AbortSignal.timeout(12000)});
   if(response.status===403)return res.status(403).json({state:'denied'});
   if(!response.ok||!response.headers.get('content-type')?.includes('application/json'))throw Error('unconfirmed');
   const raw=await response.text();if(raw.length>8192)throw Error('unconfirmed');
   const body=JSON.parse(raw);
   const digest=createHash('sha256').update(JSON.stringify(['render-kairos-v1',body.id,JSON.stringify(body.result)])).digest('hex');
   if(body.state!=='complete'||body.id!==id||body.receipt!==receipt||digest!==receipt||body.result?.dispatchAuthorized!==false)throw Error('unconfirmed');
   return res.status(200).json({state:'complete',id:body.id,result:body.result,receipt:body.receipt});
 }catch{return res.status(503).json({state:'unconfirmed'});}
};
