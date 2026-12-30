//! WebView2 search is asynchronous. Replies belong to the initiating page and query.
use super::*;

#[derive(Default)]
pub struct PageFind {
    generation: u64,
    active: Option<(u64, String, ICoreWebView2Find)>,
}
impl PageFind {
    pub fn on_tab(&self, id: u64) -> bool {
        self.active.as_ref().is_some_and(|v| v.0 == id)
    }

    pub unsafe fn end(&mut self, id: u64) {
        if self.on_tab(id) {
            if let Some((_, _, find)) = self.active.take() {
                let _ = find.Stop();
            }
        }
    }

    pub unsafe fn search(
        &mut self,
        id: u64,
        web: &ICoreWebView2,
        env: &ICoreWebView2Environment,
        query: &str,
        previous: bool,
    ) -> windows::core::Result<()> {
        if let Some((tab, term, find)) = &self.active {
            if *tab == id && query == term {
                return if previous {
                    find.FindPrevious()
                } else {
                    find.FindNext()
                };
            }
            // Stopping on every edit would send focus back to the web page.
            // Start replaces a search when its query changes.
            if *tab != id {
                self.end(*tab);
            }
        }
        let find = web.cast::<ICoreWebView2_28>()?.Find()?;
        let opts = env
            .cast::<ICoreWebView2Environment15>()?
            .CreateFindOptions()?;
        opts.SetFindTerm(&HSTRING::from(query))?;
        opts.SetSuppressDefaultFindDialog(true)?;
        opts.SetShouldHighlightAllMatches(true)?;
        self.generation = self.generation.wrapping_add(1);
        let generation = self.generation;
        find.Start(
            &opts,
            &FindStartCompletedHandler::create(Box::new(move |result| {
                post(Event::FindReady(generation, result.is_ok(), previous));
                Ok(())
            })),
        )?;
        self.active = Some((id, query.to_owned(), find));
        Ok(())
    }

    pub unsafe fn result(&self, generation: u64, ok: bool, previous: bool) -> Option<Value> {
        let (id, query, find) = self.active.as_ref()?;
        if self.generation != generation {
            return None;
        }
        let mut count = 0;
        let available = ok && find.MatchCount(&mut count).is_ok();
        if available && previous && count > 1 {
            let _ = find.FindPrevious();
        }
        Some(json!({"kind":"findResult","id":id,"query":query,
            "found":count>0,"count":count,"failed":!available}))
    }
}
