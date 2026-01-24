import { createClient } from "@supabase/supabase-js";

const supabaseUrl = "https://wdpmzrtfllmejfctftmb.supabase.co";
const supabaseAnonKey = "sb_publishable_6r9JO5v6CwOhzvUvwbxkLw_WHkSZWV4";

export const supabase = createClient(
  supabaseUrl,
  supabaseAnonKey
);
