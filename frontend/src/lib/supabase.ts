import { createClient } from '@supabase/supabase-js'

import { env } from '@/lib/env'

// The anon key is public by design: Row Level Security decides what each user can see.
export const supabase = createClient(env.supabaseUrl, env.supabaseAnonKey)
