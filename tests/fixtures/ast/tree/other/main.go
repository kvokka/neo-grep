package main
func main() { if err := run("effect"); err != nil { panic(err) } }
func (s *Server) Run(ctx context.Context) error { defer s.Close(); go s.loop(); return nil }
