function toggleSources(itemId) {
    var row = document.getElementById('sources-' + itemId);
    if (row) {
        if (row.classList.contains('expanded')) {
            row.classList.remove('expanded');
        } else {
            row.classList.add('expanded');
        }
    }
}
