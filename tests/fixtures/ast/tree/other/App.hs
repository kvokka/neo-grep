module App (load) where

import Data.Maybe (fromMaybe)

type Name = String

data Shape = Circle Double | Square Double deriving (Show, Eq)

load :: Name -> IO (Maybe Int)
load name = do
  putStrLn name
  pure (Just 1)

size :: Shape -> Double
size (Circle r) = fromMaybe 0 (Just r)
size (Square a) = a
