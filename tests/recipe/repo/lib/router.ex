defmodule Web.Router do
  @moduledoc """
  Finds the controller for a path.
  """

  defstruct routes: []

  @doc "Adds a route."
  def add(router, path, controller) do
    %{router | routes: [{path, controller} | router.routes]}
  end

  defp match_segment(":" <> name, value), do: {:ok, {name, value}}
  defp match_segment(same, same), do: :ok
  defp match_segment(_, _), do: :error
end
