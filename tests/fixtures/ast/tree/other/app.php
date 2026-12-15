<?php
TRY { run(); } CATCH (Exception $e) { THROW NEW Error("shout"); }
try { run(); } catch (Exception $e) { throw new Error("quiet"); }
FUNCTION Loud() { return "effect"; }
