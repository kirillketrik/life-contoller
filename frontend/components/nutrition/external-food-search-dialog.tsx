"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Plus, Search } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError, foodItems } from "@/lib/api";
import { FOOD_ITEMS_QUERY_KEY } from "@/lib/query-keys";
import type { ExternalFoodItem } from "@/lib/types";

/** Searches the Open Food Facts catalog and caches a selected result into
 * the user's own FoodItem table (source=external, is_verified=false) — see
 * CLAUDE.md's nutrition-module "Data source: hybrid" decision. No
 * TanStack Query cache for the search itself (plain local state, explicit
 * submit): a one-off external lookup isn't worth keying/caching, same
 * "small dataset, no debounce" reasoning already used by the food-item
 * list's own search box. */
export function ExternalFoodSearchDialog() {
  const t = useTranslations("externalFoodSearch");
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ExternalFoodItem[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);
  const [importedIds, setImportedIds] = useState<Set<string>>(new Set());

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) {
      setQuery("");
      setResults([]);
      setSearchError(null);
      setHasSearched(false);
      setImportedIds(new Set());
    }
    setOpen(nextOpen);
  }

  async function handleSearch(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setSearching(true);
    setSearchError(null);
    try {
      const response = await foodItems.externalSearch(trimmed);
      setResults(response.results);
      setHasSearched(true);
    } catch (error) {
      setSearchError(error instanceof ApiError ? error.message : t("searchFailed"));
    } finally {
      setSearching(false);
    }
  }

  const importMutation = useMutation({
    mutationFn: (item: ExternalFoodItem) => foodItems.importExternal(item),
    onSuccess: (_data, item) => {
      queryClient.invalidateQueries({ queryKey: FOOD_ITEMS_QUERY_KEY });
      setImportedIds((prev) => new Set(prev).add(item.external_id));
      toast.success(t("imported"));
    },
    onError: (error) => {
      toast.error(error instanceof ApiError ? error.message : t("importFailed"));
    },
  });

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger
        render={
          <Button variant="outline">
            <Search className="size-4" />
            {t("trigger")}
          </Button>
        }
      />
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("title")}</DialogTitle>
          <DialogDescription>{t("description")}</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSearch} className="flex gap-2">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("searchPlaceholder")}
            autoFocus
          />
          <Button type="submit" disabled={searching || !query.trim()}>
            {searching ? t("searching") : t("search")}
          </Button>
        </form>

        {searchError && <p className="text-sm text-destructive">{searchError}</p>}

        {!searchError && hasSearched && !searching && results.length === 0 && (
          <p className="text-sm text-muted-foreground">{t("noResults")}</p>
        )}

        {results.length > 0 && (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("nameHeader")}</TableHead>
                <TableHead>{t("brandHeader")}</TableHead>
                <TableHead className="text-right">{t("caloriesHeader")}</TableHead>
                <TableHead className="text-right">{t("proteinHeader")}</TableHead>
                <TableHead className="text-right">{t("fatHeader")}</TableHead>
                <TableHead className="text-right">{t("carbsHeader")}</TableHead>
                <TableHead className="text-right">{t("actionsHeader")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {results.map((item) => {
                const imported = importedIds.has(item.external_id);
                return (
                  <TableRow key={item.external_id}>
                    <TableCell className="font-medium">{item.name}</TableCell>
                    <TableCell className="text-muted-foreground">{item.brand || "—"}</TableCell>
                    <TableCell className="text-right">{item.calories_per_100g}</TableCell>
                    <TableCell className="text-right">{item.protein_per_100g}</TableCell>
                    <TableCell className="text-right">{item.fat_per_100g}</TableCell>
                    <TableCell className="text-right">{item.carbs_per_100g}</TableCell>
                    <TableCell className="text-right">
                      <Button
                        type="button"
                        variant={imported ? "ghost" : "outline"}
                        size="sm"
                        disabled={imported || importMutation.isPending}
                        onClick={() => importMutation.mutate(item)}
                      >
                        {imported ? (
                          <>
                            <Check className="size-4" />
                            {t("imported")}
                          </>
                        ) : (
                          <>
                            <Plus className="size-4" />
                            {t("import")}
                          </>
                        )}
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </DialogContent>
    </Dialog>
  );
}
