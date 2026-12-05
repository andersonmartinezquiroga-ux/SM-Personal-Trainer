// Draft. Deploy with verify_jwt=true only after contract validation.
import { handle } from "./handler.ts";
Deno.serve((req) => handle(req, (key) => Deno.env.get(key), fetch));
